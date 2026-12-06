import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('preflight', ROOT/'scripts/preflight.py')
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)

class WidthTests(unittest.TestCase):
    def test_all_control_and_override_cases(self):
        tree = ast.parse((ROOT/'patches/2026.11.2-r6/event-media.py').read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'EventMediaManager')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_photo_width')
        method.returns = None
        for arg in method.args.args: arg.annotation = None
        env = {'hashlib': hashlib, 'json': json, 'os': os, 'SNAPSHOT_WIDTH_PX': 1600}
        for name, kind in [('CameraMotionEvent','motion'),('CameraPersonEvent','person'),('CameraSoundEvent','sound')]:
            env[name] = SimpleNamespace(NAME=kind)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), '<width>', 'exec'), env)
        device = SimpleNamespace(_device_id='test-device')
        tag = hashlib.sha256(device._device_id.encode()).hexdigest()[:10]
        raw = json.dumps({tag: {'motion':480,'person':480}})
        with patch.dict(os.environ, NEST_EVENT_IMAGE_WIDTH_OVERRIDES=raw):
            for kind, width in [('motion',480),('person',480),('sound',1600)]:
                self.assertEqual(env['_photo_width'](device,SimpleNamespace(event_type=kind)), width)
            self.assertEqual(env['_photo_width'](SimpleNamespace(_device_id='other'),SimpleNamespace(event_type='motion')),1600)
        with patch.dict(os.environ, NEST_EVENT_IMAGE_WIDTH_OVERRIDES=''):
            self.assertEqual(env['_photo_width'](device,SimpleNamespace(event_type='motion')),1600)

class PreflightTests(unittest.TestCase):
    def test_invalid_overrides_rejected(self):
        for value in ['[]','{"bad":{"motion":480}}','{"0123456789":{"motion":true}}','{"0123456789":{"motion":8000}}']:
            with self.assertRaises((AssertionError,ValueError)):
                preflight.validate_widths(value)
    def test_valid_overrides(self):
        self.assertEqual(preflight.validate_widths(''),{})
        self.assertEqual(preflight.validate_widths('{"0123456789":{"motion":480}}')['0123456789']['motion'],480)
    def test_no_stage_instrumentation(self):
        self.assertNotIn('_photo_stage', (ROOT/'patches/2026.11.2-r6/event-media.py').read_text())
    def test_no_portainer_path_dependency(self):
        self.assertNotIn('portainer_data', (ROOT/'compose.yaml').read_text())
        self.assertNotIn('portainer_data', (ROOT/'scripts/deploy.sh').read_text())

if __name__ == '__main__': unittest.main()
