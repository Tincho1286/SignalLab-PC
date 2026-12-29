"""Public Python contracts must be introspectable by API clients and documentation tools."""

import ast
from importlib import import_module
import inspect
from pathlib import Path
import typing
import unittest

import signallab_pc


def annotated_definitions(source):
    """Find module functions and methods without importing unrelated entry points."""
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            members = ((node.name, child) for child in node.body)
        else:
            members = ((None, node),)
        for owner, definition in members:
            if not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            arguments = definition.args
            params = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
            params.extend(x for x in (arguments.vararg, arguments.kwarg) if x is not None)
            expected = {param.arg for param in params if param.annotation is not None}
            if definition.returns is not None:
                expected.add('return')
            if expected:
                yield owner, definition.name, expected


class PublicApiAnnotations(unittest.TestCase):
    def test_declared_types_resolve_to_the_actual_callable_signature(self):
        package = Path(signallab_pc.__file__).parent
        checked = set()
        for path in sorted(package.glob('*.py')):
            definitions = list(annotated_definitions(path.read_text(encoding='utf8')))
            if not definitions:
                continue
            module = import_module('signallab_pc.' + path.stem)
            for owner, name, expected in definitions:
                with self.subTest(module=path.stem, owner=owner, name=name):
                    scope = getattr(module, owner) if owner else module
                    member = inspect.getattr_static(scope, name)
                    if isinstance(member, (staticmethod, classmethod)):
                        member = member.__func__
                    elif isinstance(member, property):
                        member = member.fget
                    signature = inspect.signature(member)
                    hints = typing.get_type_hints(member)
                    self.assertEqual(set(hints), expected)
                    self.assertLessEqual(expected, set(signature.parameters) | {'return'})
                    self.assertTrue(all(h is not inspect.Parameter.empty for h in hints.values()))
                    checked.add(path.stem)
        self.assertLessEqual({'model', 'sdr_device', 'workflow_application', 'rf_network'}, checked)
