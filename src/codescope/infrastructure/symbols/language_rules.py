"""Language-specific symbol extraction rules for Tree-sitter syntax trees."""

from __future__ import annotations

from tree_sitter import Node

from codescope.domain.parsing import SourcePoint, SourceSpan
from codescope.domain.scanning import SourceLanguage
from codescope.domain.symbols import (
    MAX_SYMBOL_NAME_LENGTH,
    MAX_SYMBOL_QUALIFIED_NAME_LENGTH,
    SymbolKind,
    SymbolRecord,
    SymbolVisibility,
)


def get_node_text(node: Node, source_bytes: bytes) -> str:
    """Safely decode node text from raw bytes."""
    start = node.start_byte
    end = node.end_byte
    try:
        return source_bytes[start:end].decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return ""


def is_pascal_case(name: str) -> bool:
    """Check if the name is PascalCase (starts with uppercase letter)."""
    if not name:
        return False
    return name[0].isupper() and name[0].isalpha()


def has_jsx(node: Node) -> bool:
    """Iteratively search for JSX elements in a subtree."""
    stack = [node]
    while stack:
        n = stack.pop()
        ntype = n.type
        if ntype in ("jsx_element", "jsx_self_closing_element"):
            return True
        for child in n.children:
            stack.append(child)
    return False


def has_render_method(node: Node, source_bytes: bytes) -> bool:
    """Iteratively check if a class body contains a 'render' method."""
    stack = [node]
    while stack:
        n = stack.pop()
        ntype = n.type
        if ntype == "method_definition":
            name_node = n.child_by_field_name("name")
            if name_node:
                start = name_node.start_byte
                end = name_node.end_byte
                if source_bytes[start:end] == b"render":
                    return True
        for child in n.children:
            stack.append(child)
    return False


def extract_java_visibility(node: Node) -> SymbolVisibility:
    """Extract visibility modifiers for Java class members."""
    modifiers_node = None
    for child in node.children:
        if child.type == "modifiers":
            modifiers_node = child
            break
    if modifiers_node:
        for child in modifiers_node.children:
            ctype = child.type
            if ctype == "public":
                return SymbolVisibility.PUBLIC
            elif ctype == "private":
                return SymbolVisibility.PRIVATE
            elif ctype == "protected":
                return SymbolVisibility.PROTECTED
    return SymbolVisibility.UNKNOWN


def extract_symbols_from_tree(
    root: Node,
    source_bytes: bytes,
    relative_path: str,
    language: SourceLanguage,
    max_symbols: int = 5000,
) -> tuple[list[SymbolRecord], bool]:
    """Iteratively traverse the Tree-sitter tree to extract SymbolRecords.

    Keeps the collected symbol count bounded, stopping early if it exceeds max_symbols.
    """
    records: list[SymbolRecord] = []
    truncated = False

    # Stack contains: (node, parent_qualified_name, parent_kind)
    stack: list[tuple[Node, str | None, SymbolKind | None]] = [(root, None, None)]

    while stack:
        node, parent_qname, parent_kind = stack.pop()
        ntype = node.type

        extracted_kind: SymbolKind | None = None
        name_node: Node | None = None
        visibility: SymbolVisibility = SymbolVisibility.UNKNOWN

        # Apply classification rules
        if language == SourceLanguage.PYTHON:
            if ntype == "class_definition":
                extracted_kind = SymbolKind.CLASS
                name_node = node.child_by_field_name("name")
            elif ntype == "function_definition":
                name_node = node.child_by_field_name("name")
                if parent_kind == SymbolKind.CLASS:
                    extracted_kind = SymbolKind.METHOD
                else:
                    if any(c.type == "async" for c in node.children):
                        extracted_kind = SymbolKind.ASYNC_FUNCTION
                    else:
                        extracted_kind = SymbolKind.FUNCTION

        elif language == SourceLanguage.JAVA:
            if ntype == "class_declaration":
                extracted_kind = SymbolKind.CLASS
                name_node = node.child_by_field_name("name")
            elif ntype == "interface_declaration":
                extracted_kind = SymbolKind.INTERFACE
                name_node = node.child_by_field_name("name")
            elif ntype == "record_declaration":
                extracted_kind = SymbolKind.RECORD
                name_node = node.child_by_field_name("name")
            elif ntype == "enum_declaration":
                extracted_kind = SymbolKind.ENUM
                name_node = node.child_by_field_name("name")
            elif ntype == "constructor_declaration":
                extracted_kind = SymbolKind.CONSTRUCTOR
                name_node = node.child_by_field_name("name")
                visibility = extract_java_visibility(node)
            elif ntype == "method_declaration":
                extracted_kind = SymbolKind.METHOD
                name_node = node.child_by_field_name("name")
                visibility = extract_java_visibility(node)

        elif language in (SourceLanguage.JAVASCRIPT, SourceLanguage.TYPESCRIPT):
            if ntype == "class_declaration":
                name_node = node.child_by_field_name("name")
                if name_node:
                    name_str = get_node_text(name_node, source_bytes)
                    if is_pascal_case(name_str) and (
                        has_jsx(node) or has_render_method(node, source_bytes)
                    ):
                        extracted_kind = SymbolKind.COMPONENT
                    else:
                        extracted_kind = SymbolKind.CLASS
            elif ntype == "function_declaration":
                name_node = node.child_by_field_name("name")
                if name_node:
                    name_str = get_node_text(name_node, source_bytes)
                    if is_pascal_case(name_str) and has_jsx(node):
                        extracted_kind = SymbolKind.COMPONENT
                    else:
                        extracted_kind = SymbolKind.FUNCTION
            elif ntype == "method_definition":
                # Ensure it is inside a class (class_body),
                # not an object literal (object)
                if node.parent and node.parent.type == "class_body":
                    name_node = node.child_by_field_name("name")
                    if name_node:
                        name_str = get_node_text(name_node, source_bytes)
                        if name_str == "constructor":
                            extracted_kind = SymbolKind.CONSTRUCTOR
                        else:
                            extracted_kind = SymbolKind.METHOD
            elif ntype == "variable_declarator":
                val_node = node.child_by_field_name("value")
                if val_node and val_node.type in (
                    "arrow_function",
                    "function_expression",
                ):
                    name_node = node.child_by_field_name("name")
                    if name_node:
                        name_str = get_node_text(name_node, source_bytes)
                        if is_pascal_case(name_str) and has_jsx(val_node):
                            extracted_kind = SymbolKind.COMPONENT
                        else:
                            if val_node.type == "arrow_function":
                                extracted_kind = SymbolKind.ARROW_FUNCTION
                            else:
                                extracted_kind = SymbolKind.FUNCTION

            # TS-specific types
            if language == SourceLanguage.TYPESCRIPT:
                if ntype == "interface_declaration":
                    extracted_kind = SymbolKind.INTERFACE
                    name_node = node.child_by_field_name("name")
                elif ntype == "type_alias_declaration":
                    extracted_kind = SymbolKind.TYPE_ALIAS
                    name_node = node.child_by_field_name("name")
                elif ntype == "enum_declaration":
                    extracted_kind = SymbolKind.ENUM
                    name_node = node.child_by_field_name("name")

        next_parent_qname = parent_qname
        next_parent_kind = parent_kind

        # Record generation and qname scope progression
        if extracted_kind is not None and name_node is not None:
            name = get_node_text(name_node, source_bytes)
            if name and len(name) <= MAX_SYMBOL_NAME_LENGTH:
                qname = f"{parent_qname}.{name}" if parent_qname else name
                if len(qname) <= MAX_SYMBOL_QUALIFIED_NAME_LENGTH:
                    # Enforce the global extraction limit
                    if len(records) >= max_symbols:
                        truncated = True
                        break

                    start_pt = node.start_point
                    end_pt = node.end_point
                    span = SourceSpan(
                        start_byte=node.start_byte,
                        end_byte=node.end_byte,
                        start_point=SourcePoint(row=start_pt[0], column=start_pt[1]),
                        end_point=SourcePoint(row=end_pt[0], column=end_pt[1]),
                    )

                    name_start_pt = name_node.start_point
                    name_end_pt = name_node.end_point
                    name_span = SourceSpan(
                        start_byte=name_node.start_byte,
                        end_byte=name_node.end_byte,
                        start_point=SourcePoint(
                            row=name_start_pt[0], column=name_start_pt[1]
                        ),
                        end_point=SourcePoint(
                            row=name_end_pt[0], column=name_end_pt[1]
                        ),
                    )

                    records.append(
                        SymbolRecord(
                            relative_path=relative_path,
                            language=language,
                            kind=extracted_kind,
                            name=name,
                            qualified_name=qname,
                            span=span,
                            name_span=name_span,
                            parent_qualified_name=parent_qname,
                            visibility=visibility,
                        )
                    )

                    next_parent_qname = qname
                    next_parent_kind = extracted_kind

        # Push children in reverse order to maintain left-to-right DFS
        for child in reversed(node.children):
            stack.append((child, next_parent_qname, next_parent_kind))

    return records, truncated
