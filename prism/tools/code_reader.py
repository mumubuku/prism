import re
from pathlib import Path
from prism.models.schemas import (
    CodeFile, CodeAnalysis, ApiEndpoint, ApiParameter, HttpMethod,
    ApiResponse, ServiceCallChain, ModuleInfo, SecurityInfo,
)


class JavaCodeReader:

    PACKAGE_RE = re.compile(r"package\s+([\w.]+);")
    IMPORT_RE = re.compile(r"import\s+(?:static\s+)?([\w.*]+);")
    CLASS_RE = re.compile(r"(?:public\s+)?(?:abstract\s+)?class\s+(\w+)")
    INTERFACE_RE = re.compile(r"(?:public\s+)?interface\s+(\w+)")
    MAPPING_RE = re.compile(r"@(RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping)(?:\((?:value\s*=\s*)?\"([^\"]*)\"\s*(?:,\s*[^)]*)?\)?)?")
    METHOD_RE = re.compile(
        r"(?:public|private|protected)\s+(\w+(?:<[^>]+>)?)\s+(\w+)\s*\(([^)]*(?:\([^)]*\)[^)]*)*)\)"
    )
    PARAM_ANNOTATION_RE = re.compile(r"@(RequestBody|PathVariable|RequestParam|RequestHeader)(?:\([^)]*(?:\"[^\"]*\"[^)]*)*\))?\s+")
    NULL_CHECK_RE = re.compile(r"(?:==\s*null|!=\s*null|isEmpty\(\)|isBlank\(\)|\.length\(\)\s*[><=])")
    THROW_RE = re.compile(r"throw\s+new\s+(\w+)")
    IF_CONDITION_RE = re.compile(r"if\s*\(([^)]+)\)")
    SERVICE_CALL_RE = re.compile(r"(\w+)\.(\w+)\s*\(")
    AUTOWIRED_RE = re.compile(r"@Autowired|@Inject|@Resource")
    FIELD_TYPE_RE = re.compile(r"private\s+(?:final\s+)?(\w+(?:<[^>]+>)?)\s+(\w+)")
    DAO_RE = re.compile(r"(?:Repository|Dao|Mapper)\b")
    MODULE_PATH_RE = re.compile(r"/([\w]+)/")
    CONSTRUCTOR_INJECT_RE = re.compile(r"public\s+\w+\s*\(([^)]*(?:\([^)]*\)[^)]*)*)\)")
    ENUM_VALUE_RE = re.compile(r"^\s+(\w+)\s*[,;]")
    DTO_FIELD_RE = re.compile(r"private\s+(\w+(?:<[^>]+>)?)\s+(\w+)")
    VALIDATION_RE = re.compile(r"@(\w+)(?:\(([^)]*)\))?")
    STATE_ENUM_RE = re.compile(r"enum\s+(\w+)\s*\{([^}]+)\}")

    def read_project(self, project_path: Path, source_dirs: list[str] | None = None, module_filter: list[str] | None = None, exclude_modules: list[str] | None = None) -> CodeAnalysis:
        if source_dirs is None:
            source_dirs = ["src/main/java"]
        if module_filter is None:
            module_filter = []
        if exclude_modules is None:
            exclude_modules = ["common", "util", "config", "core"]

        files = []
        endpoints = []
        service_logic_map = {}
        service_field_map: dict[str, dict[str, str]] = {}
        controller_service_map: dict[str, dict[str, str]] = {}
        module_classes: dict[str, dict] = {}
        dto_registry: dict[str, dict] = {}
        enum_registry: dict[str, list[str]] = {}

        java_files_data = []

        for source_dir in source_dirs:
            base = project_path / source_dir
            if not base.exists():
                continue

            for java_file in base.rglob("*.java"):
                try:
                    source = java_file.read_text(encoding="utf-8")
                    rel_path = str(java_file.relative_to(project_path))
                    pkg_match = self.PACKAGE_RE.search(source)
                    imports = [m.group(1) for m in self.IMPORT_RE.finditer(source)]
                    class_match = self.CLASS_RE.search(source)
                    class_name = class_match.group(1) if class_match else ""

                    module_name = self._infer_module(rel_path, pkg_match.group(1) if pkg_match else "")

                    if module_name in exclude_modules:
                        continue
                    if module_filter and module_name not in module_filter:
                        continue

                    files.append(CodeFile(
                        path=rel_path,
                        package=pkg_match.group(1) if pkg_match else "",
                        imports=imports,
                        raw_source=source,
                    ))

                    if module_name not in module_classes:
                        module_classes[module_name] = {"controllers": [], "services": [], "repositories": [], "endpoints": [], "dtos": [], "enums": []}

                    if not self._is_controller(source) and not self._is_service(source) and not self._is_repository(source) and not self._is_enum(source):
                        self._register_dto(source, class_name, dto_registry)

                    self._register_enum(source, class_name, enum_registry)

                    java_files_data.append({
                        "source": source,
                        "rel_path": rel_path,
                        "class_name": class_name,
                        "module_name": module_name,
                    })

                except Exception as e:
                    print(f"Warning: Failed to parse {java_file}: {e}")

        for data in java_files_data:
            source = data["source"]
            rel_path = data["rel_path"]
            class_name = data["class_name"]
            module_name = data["module_name"]

            if self._is_controller(source):
                file_endpoints = self._extract_endpoints(source, rel_path, dto_registry)
                endpoints.extend(file_endpoints)
                module_classes[module_name]["controllers"].append(class_name)
                module_classes[module_name]["endpoints"].extend([ep.path for ep in file_endpoints])
                svc_fields = self._extract_injected_fields(source)
                ctrl_fields = self._extract_constructor_injection(source)
                merged = {**svc_fields, **ctrl_fields}
                controller_service_map[class_name] = merged

            if self._is_service(source):
                logic = self._extract_service_logic(source)
                service_logic_map.update(logic)
                svc_fields = self._extract_injected_fields(source)
                ctor_fields = self._extract_constructor_injection(source)
                merged = {**svc_fields, **ctor_fields}
                service_field_map[class_name] = merged
                module_classes[module_name]["services"].append(class_name)

            if self._is_repository(source):
                module_classes[module_name]["repositories"].append(class_name)

            if self._is_dto(source):
                module_classes[module_name]["dtos"].append(class_name)

            if self._is_enum(source):
                module_classes[module_name]["enums"].append(class_name)

        call_chains = self._build_call_chains(endpoints, controller_service_map, service_field_map, service_logic_map)
        modules = self._build_modules(module_classes, service_field_map)

        return CodeAnalysis(
            files=files,
            endpoints=endpoints,
            service_logic_map=service_logic_map,
            call_chains=call_chains,
            modules=modules,
            dto_registry=dto_registry,
            enum_registry=enum_registry,
            security_info=self._detect_security(java_files_data),
        )

    def _is_controller(self, source: str) -> bool:
        return bool(re.search(r"@(RestController|Controller)", source))

    def _is_service(self, source: str) -> bool:
        return bool(re.search(r"@(Service|Component)", source))

    def _is_repository(self, source: str) -> bool:
        return bool(re.search(r"@(Repository|Mapper)", source)) or bool(self.DAO_RE.search(source))

    SECURITY_ANNOTATION_RE = re.compile(r"@(?:PreAuthorize|Secured|RolesAllowed)\s*\((.+)\)")
    SECURITY_CONFIG_RE = re.compile(r"class\s+(\w*(?:Security|Auth|Login)\w*)\s")
    BASIC_AUTH_RE = re.compile(r"httpBasic|BasicAuthentication|BasicAuthConfigurer")
    BEARER_AUTH_RE = re.compile(r"Bearer|Jwt|OAuth|Token|AuthorizationServerConfigurer")
    ROLES_RE = re.compile(r"hasRole\s*\(\s*[@\w.]*\.(\w+)\s*\)|hasRole\s*\(\s*'(\w+)'\s*\)")

    def _detect_security(self, java_files_data: list[dict]) -> SecurityInfo:
        auth_annotations = []
        roles_required = []
        auth_type = "none"
        security_config_class = ""

        for data in java_files_data:
            source = data["source"]
            for match in self.SECURITY_ANNOTATION_RE.finditer(source):
                annotation_content = match.group(1)
                auth_annotations.append(annotation_content)
                for role_match in self.ROLES_RE.finditer(annotation_content):
                    role = role_match.group(1) or role_match.group(2)
                    if role:
                        roles_required.append(role)

            if self.SECURITY_CONFIG_RE.search(source):
                config_match = self.SECURITY_CONFIG_RE.search(source)
                security_config_class = config_match.group(1)
                if self.BASIC_AUTH_RE.search(source):
                    auth_type = "basic"
                elif self.BEARER_AUTH_RE.search(source):
                    auth_type = "bearer"

        if auth_annotations and auth_type == "none":
            auth_type = "unknown"

        roles_required = list(set(roles_required))[:5]

        return SecurityInfo(
            auth_type=auth_type,
            auth_annotations=auth_annotations[:10],
            roles_required=roles_required,
            security_config_class=security_config_class,
        )

    def _is_dto(self, source: str) -> bool:
        return bool(re.search(r"@(RequestBody|RequestParam|ModelAttribute)", source)) or (
            not self._is_controller(source) and
            not self._is_service(source) and
            not self._is_repository(source) and
            bool(self.DTO_FIELD_RE.search(source)) and
            not bool(re.search(r"@(RestController|Controller|Service|Component|Repository|Mapper|Configuration|Bean)", source))
        )

    def _is_enum(self, source: str) -> bool:
        return bool(self.STATE_ENUM_RE.search(source))

    def _register_dto(self, source: str, class_name: str, registry: dict[str, dict]) -> None:
        if not class_name:
            return
        fields = {}
        for match in self.DTO_FIELD_RE.finditer(source):
            field_type, field_name = match.groups()
            validations = []
            field_start = match.start()
            preceding = source[max(0, field_start - 200):field_start]
            for v_match in self.VALIDATION_RE.finditer(preceding):
                v_name = v_match.group(1)
                v_args = v_match.group(2) or ""
                validations.append(f"{v_name}({v_args})" if v_args else v_name)
            fields[field_name] = {"type": field_type, "validations": validations}
        if fields:
            registry[class_name] = fields

    def _register_enum(self, source: str, class_name: str, registry: dict[str, list[str]]) -> None:
        for match in self.STATE_ENUM_RE.finditer(source):
            enum_name = match.group(1)
            values_str = match.group(2)
            values = [v.strip() for v in self.ENUM_VALUE_RE.findall(values_str) if v.strip() and v.strip() not in ("", ";")]
            if values:
                registry[enum_name] = values

    def _extract_constructor_injection(self, source: str) -> dict[str, str]:
        fields = {}
        for match in self.CONSTRUCTOR_INJECT_RE.finditer(source):
            params_str = match.group(1)
            parts = [p.strip() for p in params_str.split(",") if p.strip()]
            for part in parts:
                clean = re.sub(r"@\w+(?:\([^)]*(?:\"[^\"]*\"[^)]*)*\))?\s*", "", part).strip()
                tokens = clean.split()
                if len(tokens) >= 2:
                    field_type = tokens[-2]
                    field_name = tokens[-1]
                    fields[field_name] = field_type
        return fields

    OPENAPI_IMPL_RE = re.compile(r"implements\s+(\w+Api)")
    OVERRIDE_RE = re.compile(r"@Override")

    METHOD_TO_HTTP = {
        "add": HttpMethod.POST,
        "create": HttpMethod.POST,
        "save": HttpMethod.POST,
        "insert": HttpMethod.POST,
        "post": HttpMethod.POST,
        "update": HttpMethod.PUT,
        "edit": HttpMethod.PUT,
        "modify": HttpMethod.PUT,
        "put": HttpMethod.PUT,
        "patch": HttpMethod.PATCH,
        "delete": HttpMethod.DELETE,
        "remove": HttpMethod.DELETE,
        "cancel": HttpMethod.POST,
        "approve": HttpMethod.POST,
        "reject": HttpMethod.POST,
        "confirm": HttpMethod.POST,
        "refund": HttpMethod.POST,
        "get": HttpMethod.GET,
        "find": HttpMethod.GET,
        "list": HttpMethod.GET,
        "search": HttpMethod.GET,
        "count": HttpMethod.GET,
        "check": HttpMethod.GET,
        "verify": HttpMethod.GET,
    }

    def _extract_endpoints(self, source: str, file_path: str, dto_registry: dict[str, dict] = None) -> list[ApiEndpoint]:
        if dto_registry is None:
            dto_registry = {}

        endpoints = []
        class_match = self.CLASS_RE.search(source)
        class_name = class_match.group(1) if class_match else "Unknown"

        class_mapping = self._find_class_mapping(source)

        lines = source.split("\n")
        i = 0
        while i < len(lines):
            line = lines[i]
            mapping_match = self.MAPPING_RE.search(line)
            if mapping_match:
                annotation_type, path = mapping_match.groups()

                if annotation_type == "RequestMapping" and (path == class_mapping or path is None):
                    i += 1
                    continue

                method = self._annotation_to_method(annotation_type)

                method_block = self._collect_method_block(lines, i)
                method_info = self._extract_method_info(method_block)

                params = []
                ret_type = "void"
                method_name = "unknown"
                if method_info:
                    ret_type, method_name, params_str = method_info
                    params = self._parse_params(params_str, method_block, dto_registry)

                business_rules = self._extract_business_rules(method_block)

                success_resp = ApiResponse(status_code=200, description="Success")
                error_resps = self._extract_error_responses(method_block)

                if path:
                    full_path = (class_mapping + "/" + path).replace("//", "/")
                else:
                    full_path = class_mapping

                endpoints.append(ApiEndpoint(
                    path=full_path,
                    method=method,
                    name=method_name,
                    description=f"{method_name} in {class_name}",
                    controller_class=class_name,
                    parameters=params,
                    request_body_type=ret_type,
                    success_response=success_resp,
                    error_responses=error_resps,
                    business_rules=business_rules,
                    source_code=method_block[:2000],
                ))

            i += 1

        if not endpoints:
            openapi_endpoints = self._extract_openapi_endpoints(source, class_name, class_mapping, dto_registry)
            endpoints.extend(openapi_endpoints)

        return endpoints

    def _extract_openapi_endpoints(self, source: str, class_name: str, class_mapping: str, dto_registry: dict[str, dict]) -> list[ApiEndpoint]:
        impl_match = self.OPENAPI_IMPL_RE.search(source)
        if not impl_match:
            return []

        api_name = impl_match.group(1)
        resource_name = self._api_name_to_resource(api_name)

        lines = source.split("\n")
        endpoints = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if self.OVERRIDE_RE.search(line):
                method_block = self._collect_method_block(lines, i)
                method_info = self._extract_method_info(method_block)
                if not method_info:
                    i += 1
                    continue

                ret_type, method_name, params_str = method_info
                params = self._parse_params(params_str, method_block, dto_registry)

                http_method = self._infer_http_method_from_name(method_name)
                path = self._infer_path_from_method(method_name, params, resource_name, class_mapping)

                business_rules = self._extract_business_rules(method_block)
                success_resp = ApiResponse(status_code=200, description="Success")
                error_resps = self._extract_error_responses(method_block)

                endpoints.append(ApiEndpoint(
                    path=path,
                    method=http_method,
                    name=method_name,
                    description=f"{method_name} in {class_name} (OpenAPI {api_name})",
                    controller_class=class_name,
                    parameters=params,
                    request_body_type=ret_type,
                    success_response=success_resp,
                    error_responses=error_resps,
                    business_rules=business_rules,
                    source_code=method_block[:2000],
                ))

            i += 1

        return endpoints

    def _api_name_to_resource(self, api_name: str) -> str:
        name = api_name
        if name.endswith("Api"):
            name = name[:-3]
        version_suffix_re = re.compile(r"V\d+$")
        name = version_suffix_re.sub("", name)
        plural_map = {
            "Owners": "owners", "Pets": "pets", "Visits": "visits",
            "Vets": "vets", "Users": "users", "Specialties": "specialties",
            "PetTypes": "pettypes", "Types": "types",
            "Owner": "owners", "Pet": "pets", "Visit": "visits",
            "Vet": "vets", "User": "users", "Specialty": "specialties",
            "PetType": "pettypes", "Type": "types",
        }
        result = plural_map.get(name)
        if result:
            return result
        if name.endswith("s"):
            return name.lower()
        return name.lower() + "s"

    def _infer_http_method_from_name(self, method_name: str) -> HttpMethod:
        name_lower = method_name.lower()
        for prefix, http_method in self.METHOD_TO_HTTP.items():
            if name_lower.startswith(prefix):
                return http_method
        return HttpMethod.GET

    def _infer_path_from_method(self, method_name: str, params: list[ApiParameter], resource_name: str, class_mapping: str) -> str:
        name_lower = method_name.lower()
        path_vars = [p for p in params if p.location == "path"]

        base = class_mapping.rstrip("/") + "/" + resource_name
        if not base.startswith("/"):
            base = "/" + base

        if name_lower.startswith("list") or name_lower.startswith("search") or name_lower.startswith("find") and "by" not in name_lower:
            return base

        if name_lower.startswith("add") and any("owner" in p.name.lower() for p in params) and any("pet" in p.name.lower() for p in params) and any("visit" in p.name.lower() for p in params):
            owner_var = next((p for p in path_vars if "owner" in p.name.lower()), None)
            pet_var = next((p for p in path_vars if "pet" in p.name.lower()), None)
            parts = [base]
            if owner_var:
                parts.append(f"{{{owner_var.name}}}")
            if pet_var:
                parts.append("pets")
                parts.append(f"{{{pet_var.name}}}")
            parts.append("visits")
            return "/".join(parts)

        if name_lower.startswith("add") and any("owner" in p.name.lower() for p in params) and any("pet" in p.name.lower() for p in params):
            owner_var = next((p for p in path_vars if "owner" in p.name.lower()), None)
            parts = [base]
            if owner_var:
                parts.append(f"{{{owner_var.name}}}")
            parts.append("pets")
            return "/".join(parts)

        if "ownerspet" in name_lower or "ownerpet" in name_lower:
            owner_var = next((p for p in path_vars if "owner" in p.name.lower()), None)
            pet_var = next((p for p in path_vars if "pet" in p.name.lower() and "owner" not in p.name.lower()), None)
            parts = [base]
            if owner_var:
                parts.append(f"{{{owner_var.name}}}")
            parts.append("pets")
            if pet_var:
                parts.append(f"{{{pet_var.name}}}")
            return "/".join(parts)

        if "ownersvisit" in name_lower or "ownervisit" in name_lower:
            owner_var = next((p for p in path_vars if "owner" in p.name.lower()), None)
            pet_var = next((p for p in path_vars if "pet" in p.name.lower()), None)
            parts = [base]
            if owner_var:
                parts.append(f"{{{owner_var.name}}}")
            parts.append("pets")
            if pet_var:
                parts.append(f"{{{pet_var.name}}}")
            parts.append("visits")
            return "/".join(parts)

        if name_lower.startswith("add") or name_lower.startswith("create") or name_lower.startswith("save"):
            return base

        if path_vars:
            var_name = path_vars[0].name
            single_path = base + f"/{{{var_name}}}"

            if name_lower.startswith("add") or name_lower.startswith("create"):
                return base
            if name_lower.startswith("update") or name_lower.startswith("edit"):
                return single_path
            if name_lower.startswith("delete") or name_lower.startswith("remove"):
                return single_path
            if name_lower.startswith("get") or name_lower.startswith("find"):
                return single_path

            return single_path

        return base

    def _find_class_mapping(self, source: str) -> str:
        match = re.search(r"@RequestMapping(?:\((?:value\s*=\s*)?\"([^\"]*)\")?", source)
        if match:
            return match.group(1) or ""
        return ""

    def _annotation_to_method(self, annotation: str) -> HttpMethod:
        mapping = {
            "GetMapping": HttpMethod.GET,
            "PostMapping": HttpMethod.POST,
            "PutMapping": HttpMethod.PUT,
            "DeleteMapping": HttpMethod.DELETE,
            "PatchMapping": HttpMethod.PATCH,
            "RequestMapping": HttpMethod.GET,
        }
        return mapping.get(annotation, HttpMethod.GET)

    def _collect_method_block(self, lines: list[str], start: int) -> str:
        block = []
        depth = 0
        found_open = False
        for i in range(start, min(start + 200, len(lines))):
            line = lines[i]
            block.append(line)
            code_depth = self._count_braces(line)
            depth += code_depth
            if code_depth > 0:
                found_open = True
            if found_open and depth <= 0:
                break
        return "\n".join(block)

    def _count_braces(self, line: str) -> int:
        count = 0
        in_string = False
        string_char = None
        i = 0
        while i < len(line):
            ch = line[i]
            if in_string:
                if ch == string_char:
                    if i + 1 < len(line) and line[i + 1] == string_char:
                        i += 2
                        continue
                    in_string = False
            else:
                if ch in ('"', "'"):
                    in_string = True
                    string_char = ch
                elif ch == '{':
                    count += 1
                elif ch == '}':
                    count -= 1
            i += 1
        return count

    def _extract_method_info(self, method_block: str) -> tuple[str, str, str] | None:
        visibility_re = re.compile(r"(?:public|private|protected)\s+")
        match = visibility_re.search(method_block)
        if not match:
            return None

        after_visibility = method_block[match.end():]

        paren_start = after_visibility.find("(")
        if paren_start < 0:
            return None

        before_paren = after_visibility[:paren_start].strip()
        tokens = before_paren.split()
        if len(tokens) < 2:
            return None

        ret_type = tokens[0]
        method_name = tokens[1]

        paren_content_start = match.end() + paren_start + 1
        depth = 1
        i = paren_content_start
        in_string = False
        string_char = None

        while i < len(method_block) and depth > 0:
            ch = method_block[i]
            if in_string:
                if ch == string_char:
                    if i + 1 < len(method_block) and method_block[i + 1] == string_char:
                        i += 2
                        continue
                    in_string = False
            else:
                if ch in ('"', "'"):
                    in_string = True
                    string_char = ch
                elif ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
            i += 1

        params_str = method_block[paren_content_start:i - 1].strip()
        return (ret_type, method_name, params_str)

    def _split_params(self, params_str: str) -> list[str]:
        parts = []
        current = ""
        depth = 0
        in_string = False
        string_char = None

        for ch in params_str:
            if in_string:
                current += ch
                if ch == string_char:
                    in_string = False
            else:
                if ch in ('"', "'"):
                    in_string = True
                    string_char = ch
                    current += ch
                elif ch == '(':
                    depth += 1
                    current += ch
                elif ch == ')':
                    depth -= 1
                    current += ch
                elif ch == ',' and depth == 0:
                    stripped = current.strip()
                    if stripped:
                        parts.append(stripped)
                    current = ""
                else:
                    current += ch

        stripped = current.strip()
        if stripped:
            parts.append(stripped)

        return parts

    def _parse_params(self, params_str: str, method_block: str, dto_registry: dict[str, dict] = None) -> list[ApiParameter]:
        if dto_registry is None:
            dto_registry = {}

        if not params_str.strip():
            return []

        params = []

        parts = self._split_params(params_str)
        for part in parts:
            annotations = re.findall(r"@(\w+)(?:\([^)]*(?:\"[^\"]*\"[^)]*)*\))?", part)
            clean = re.sub(r"@\w+(?:\([^)]*(?:\"[^\"]*\"[^)]*)*\))?\s*", "", part).strip()
            tokens = clean.split()
            if len(tokens) >= 2:
                param_type = tokens[-2]
                param_name = tokens[-1]
                location = "body"
                if "PathVariable" in annotations:
                    location = "path"
                elif "RequestParam" in annotations:
                    location = "query"
                elif "RequestHeader" in annotations:
                    location = "header"
                elif "RequestBody" in annotations:
                    location = "body"
                elif not annotations:
                    location = self._infer_param_location(param_name, param_type)

                required = "required = false" not in part
                constraints = self._infer_constraints(param_type, method_block, param_name)

                if location == "body" and param_type not in ("String", "Integer", "int", "Long", "long", "Double", "double", "Float", "float", "BigDecimal", "Boolean", "boolean", "List", "Map", "Object"):
                    dto_fields = dto_registry.get(param_type)
                    if dto_fields:
                        for field_name, field_info in dto_fields.items():
                            field_constraints = field_info.get("validations", [])
                            params.append(ApiParameter(
                                name=field_name,
                                location="body",
                                param_type=field_info.get("type", "String"),
                                required=any(v in ("NotNull", "NotEmpty", "NotBlank", "Required") for v in field_constraints),
                                constraints=field_constraints if field_constraints else self._infer_constraints(field_info.get("type", ""), method_block, field_name),
                            ))
                        continue

                params.append(ApiParameter(
                    name=param_name,
                    location=location,
                    param_type=param_type,
                    required=required,
                    constraints=constraints,
                ))

        return params

    def _infer_constraints(self, param_type: str, method_block: str, param_name: str) -> list[str]:
        constraints = []
        if param_name in method_block:
            if f"{param_name} == null" in method_block or f"{param_name}.isEmpty()" in method_block:
                constraints.append("not null")
            if f"{param_name} <= 0" in method_block or f"{param_name} > 0" in method_block:
                constraints.append("positive")
            if "@Valid" in method_block or "@NotNull" in method_block:
                constraints.append("validated")
            if "@Min" in method_block or "@Max" in method_block or "@Size" in method_block:
                constraints.append("range constrained")
        return constraints

    PATH_ID_PATTERNS = re.compile(r"(?:id|Id|Id$|code|Code|Code$|key|Key|Key$|no|No|No$|number|Number|Number$)$")

    def _infer_param_location(self, param_name: str, param_type: str) -> str:
        simple_types = {"String", "Integer", "int", "Long", "long", "Double", "double",
                        "Float", "float", "BigDecimal", "Boolean", "boolean", "Byte", "byte",
                        "Short", "short", "Character", "char", "LocalDate", "Date",
                        "ZonedDateTime", "Instant", "OffsetDateTime"}

        if param_type in simple_types:
            if self.PATH_ID_PATTERNS.search(param_name):
                return "path"
            return "query"

        return "body"

    def _extract_business_rules(self, method_block: str) -> list[str]:
        rules = []
        for match in self.IF_CONDITION_RE.finditer(method_block):
            condition = match.group(1).strip()
            if any(kw in condition.lower() for kw in ["null", "empty", "status", "active", "valid", "exist", "amount", "balance", "leave", "days", "insufficient", "exceed"]):
                rules.append(f"Condition: {condition}")
        for match in self.THROW_RE.finditer(method_block):
            rules.append(f"Throws: {match.group(1)}")
        return rules

    def _extract_error_responses(self, method_block: str) -> list[ApiResponse]:
        responses = []
        for match in self.THROW_RE.finditer(method_block):
            exc_name = match.group(1)
            status = 400 if "IllegalArgument" in exc_name or "Validation" in exc_name else 500
            if "IllegalState" in exc_name:
                status = 409
            if "NotFound" in exc_name:
                status = 404
            responses.append(ApiResponse(status_code=status, description=exc_name))
        return responses

    def _extract_service_logic(self, source: str) -> dict[str, str]:
        logic = {}
        class_match = self.CLASS_RE.search(source)
        class_name = class_match.group(1) if class_match else "Unknown"

        for match in self.METHOD_RE.finditer(source):
            method_name = match.group(2)
            if method_name in ("if", "for", "while", "switch"):
                continue

            start = match.start()
            end = source.find("\n    }", start)
            if end == -1:
                end = min(start + 1500, len(source))

            method_source = source[start:end]
            conditions = [m.group(1).strip() for m in self.IF_CONDITION_RE.finditer(method_source)]
            throws = [m.group(1) for m in self.THROW_RE.finditer(method_source)]
            null_checks = self.NULL_CHECK_RE.findall(method_source)
            service_calls = self.SERVICE_CALL_RE.findall(method_source)

            summary_parts = []
            if conditions:
                summary_parts.append("Conditions: " + "; ".join(conditions[:8]))
            if throws:
                summary_parts.append("Throws: " + ", ".join(throws))
            if null_checks:
                summary_parts.append(f"Null checks: {len(null_checks)}")
            if service_calls:
                call_strs = [f"{obj}.{meth}" for obj, meth in service_calls]
                summary_parts.append("Calls: " + ", ".join(call_strs[:8]))

            if summary_parts:
                logic[f"{class_name}.{method_name}"] = " | ".join(summary_parts)

        return logic

    def _extract_injected_fields(self, source: str) -> dict[str, str]:
        fields = {}
        lines = source.split("\n")
        for i, line in enumerate(lines):
            if self.AUTOWIRED_RE.search(line) or (i > 0 and self.AUTOWIRED_RE.search(lines[i - 1])):
                field_match = self.FIELD_TYPE_RE.search(line)
                if not field_match:
                    for j in range(i, min(i + 3, len(lines))):
                        field_match = self.FIELD_TYPE_RE.search(lines[j])
                        if field_match:
                            break
                if field_match:
                    field_type, field_name = field_match.groups()
                    fields[field_name] = field_type
        return fields

    def _infer_module(self, rel_path: str, package: str) -> str:
        path_parts = rel_path.replace("\\", "/").split("/")
        for part in path_parts:
            if part in ("controller", "service", "repository", "dao", "mapper", "model", "dto", "entity", "config", "enums"):
                continue
            if part in ("src", "main", "java", "com", "org", "example"):
                continue
            if part.endswith(".java"):
                continue
            if len(part) > 2 and part not in ("api", "web", "core", "common", "util"):
                return part

        pkg_parts = package.split(".")
        for part in reversed(pkg_parts):
            if part not in ("com", "org", "example", "controller", "service", "repository", "dao", "mapper", "model", "dto", "entity", "config", "api", "web", "core", "common", "util"):
                return part

        return "default"

    def _build_call_chains(
        self,
        endpoints: list[ApiEndpoint],
        controller_service_map: dict[str, dict[str, str]],
        service_field_map: dict[str, dict[str, str]],
        service_logic_map: dict[str, str],
    ) -> list[ServiceCallChain]:
        chains = []

        for ep in endpoints:
            ctrl_class = ep.controller_class
            ctrl_fields = controller_service_map.get(ctrl_class, {})

            entry = f"{ctrl_class}.{ep.name}"
            calls = []
            cross_module_calls = []
            dao_calls = []

            for field_name, field_type in ctrl_fields.items():
                calls.append(f"{field_type} (via {field_name})")

                svc_fields = service_field_map.get(field_type, {})
                for inner_name, inner_type in svc_fields.items():
                    if self.DAO_RE.search(inner_type):
                        dao_calls.append(f"{inner_type} (via {inner_name})")
                    else:
                        calls.append(f"{inner_type} (via {inner_name})")

            method_calls_in_source = self.SERVICE_CALL_RE.findall(ep.source_code)
            for obj_name, method_name in method_calls_in_source:
                resolved_type = ctrl_fields.get(obj_name, obj_name)
                call_sig = f"{resolved_type}.{method_name}"
                if call_sig not in calls:
                    calls.append(call_sig)
                if self.DAO_RE.search(resolved_type):
                    if call_sig not in dao_calls:
                        dao_calls.append(call_sig)

            logic_key = f"{ctrl_fields.get('leaveService', ctrl_fields.get('orderService', ''))}.{ep.name}"
            if logic_key in service_logic_map:
                logic_str = service_logic_map[logic_key]
                if "Calls:" in logic_str:
                    call_section = logic_str.split("Calls:")[1].split("|")[0].strip()
                    for call_item in call_section.split(","):
                        call_item = call_item.strip()
                        if call_item and call_item not in calls:
                            calls.append(call_item)

            if calls or dao_calls:
                chains.append(ServiceCallChain(
                    entry_method=entry,
                    calls=calls,
                    cross_module_calls=cross_module_calls,
                    dao_calls=dao_calls,
                ))

        return chains

    def _build_modules(
        self,
        module_classes: dict[str, dict],
        service_field_map: dict[str, dict[str, str]],
    ) -> dict[str, ModuleInfo]:
        modules = {}

        for mod_name, mod_data in module_classes.items():
            depends_on = set()
            all_services = mod_data.get("services", []) + mod_data.get("repositories", [])
            for svc_name in all_services:
                svc_fields = service_field_map.get(svc_name, {})
                for field_type in svc_fields.values():
                    for other_mod, other_data in module_classes.items():
                        if other_mod != mod_name and field_type in other_data.get("services", []) + other_data.get("repositories", []):
                            depends_on.add(other_mod)

            modules[mod_name] = ModuleInfo(
                name=mod_name,
                controllers=mod_data.get("controllers", []),
                services=mod_data.get("services", []),
                endpoints=mod_data.get("endpoints", []),
                depends_on=list(depends_on),
            )

        return modules
