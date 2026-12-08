#!/usr/bin/env python3
"""Comprehensive tests for Draw Things Saved Presets Sync (dt:sync)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

import config as dt_config  # noqa: E402
import generate  # noqa: E402
import helpers  # noqa: E402
import list_preset_sync  # noqa: E402
import preset_sync  # noqa: E402
import shoots  # noqa: E402
import sync_action  # noqa: E402


SAMPLE_CONFIGS = [
    {
        "name": "Flux Dev Portrait",
        "configuration": {
            "model": "flux_1_dev_q8p.ckpt",
            "width": 896,
            "height": 1152,
            "steps": 24,
            "guidanceScale": 3.5,
            "loras": [{"file": "portrait_lora_f16.ckpt", "weight": 0.75}],
        },
    },
    {
        "name": "Z Turbo Fast\\1",
        "configuration": {
            "model": "z_image_turbo_1.0_q8p.ckpt",
            "width": 1024,
            "height": 1024,
            "steps": 8,
            "guidanceScale": 1.0,
            "t5Text": r"C:\path\with\backslashes\1\n",
            "loras": [],
        },
    },
]


class PresetSyncTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.models_dir = self.root / "Models"
        self.scripts_dir = self.root / "Scripts"
        self.cfg_dir = self.root / "alfred_config"
        self.launch_agents_dir = self.root / "LaunchAgents"
        self.models_dir.mkdir(parents=True)
        self.scripts_dir.mkdir(parents=True)
        self.cfg_dir.mkdir(parents=True)
        self.launch_agents_dir.mkdir(parents=True)

        self.configs_file = self.models_dir / "custom_configs.json"
        self.configs_file.write_text(json.dumps(SAMPLE_CONFIGS), encoding="utf-8")

        self.plist_path = self.launch_agents_dir / f"{preset_sync.LAUNCHAGENT_LABEL}.plist"
        self.state_file = self.cfg_dir / "preset_sync_state.json"

        self.patches = [
            mock.patch.object(helpers, "CONFIG_DIR", self.cfg_dir),
            mock.patch.object(helpers, "CONFIG_FILE", self.cfg_dir / "config.json"),
            mock.patch.object(shoots, "CONFIG_DIR", self.cfg_dir),
            mock.patch.object(shoots, "SHOOTS_FILE", self.cfg_dir / "shoots.json"),
            mock.patch.object(preset_sync, "CONFIG_DIR", self.cfg_dir),
            mock.patch.object(preset_sync, "STATE_FILE", self.state_file),
            mock.patch.object(preset_sync, "get_launchagent_path", return_value=self.plist_path),
            mock.patch.dict(
                os.environ,
                {
                    "CUSTOM_CONFIGS_PATH": str(self.configs_file),
                    "DRAWTHINGS_SCRIPTS_DIR": str(self.scripts_dir),
                },
                clear=False,
            ),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def test_load_and_format_presets_including_missing_and_malformed(self):
        entries, presets_map = preset_sync.load_saved_presets(self.configs_file)
        self.assertEqual(len(entries), 2)
        self.assertIn("Flux Dev Portrait", presets_map)
        self.assertIn("Z Turbo Fast\\1", presets_map)

        summary = preset_sync.format_preset_summary(entries[0])
        self.assertIn("flux_1_dev_q8p.ckpt", summary)
        self.assertIn("896x1152", summary)
        self.assertIn("24 steps", summary)
        self.assertIn("CFG 3.5", summary)
        self.assertIn("portrait_lora_f16.ckpt", summary)

        missing = preset_sync.inspect_presets_source(self.root / "missing.json")
        self.assertFalse(missing["exists"])
        self.assertFalse(missing["valid"])
        self.assertEqual(preset_sync.load_saved_presets(self.root / "missing.json"), ([], {}))

        bad_json = self.root / "bad.json"
        bad_json.write_text("{not valid json", encoding="utf-8")
        bad_info = preset_sync.inspect_presets_source(bad_json)
        self.assertTrue(bad_info["exists"])
        self.assertFalse(bad_info["valid"])
        self.assertEqual(preset_sync.load_saved_presets(bad_json), ([], {}))

        not_list = self.root / "dict.json"
        not_list.write_text('{"foo": "bar"}', encoding="utf-8")
        not_list_info = preset_sync.inspect_presets_source(not_list)
        self.assertFalse(not_list_info["valid"])

    def test_path_resolution_handles_directory_and_file_overrides(self):
        self.assertEqual(
            preset_sync.get_custom_configs_path({"custom_configs_path": str(self.models_dir)}),
            self.models_dir / "custom_configs.json",
        )
        self.assertEqual(
            preset_sync.get_custom_configs_path({"custom_configs_path": str(self.configs_file)}),
            self.configs_file,
        )
        self.assertEqual(
            preset_sync.get_drawthings_scripts_dir({"drawthings_scripts_dir": str(self.scripts_dir)}),
            self.scripts_dir,
        )

    def test_sync_marker_replacement_idempotent_and_backslash_safe(self):
        _, presets_map = preset_sync.load_saved_presets(self.configs_file)
        initial = (
            "//@api-1.0\n\n"
            f"{preset_sync.MARKER_START}\nconst SAVED_PRESETS = {{}};\n{preset_sync.MARKER_END}\n\n"
            "console.log('hi');\n"
        )
        updated, changed = preset_sync.sync_script_text(initial, presets_map)
        self.assertTrue(changed)
        self.assertIn("Flux Dev Portrait", updated)
        self.assertIn("Z Turbo Fast\\\\1", updated)
        self.assertIn("console.log('hi');", updated)
        self.assertTrue(preset_sync.script_is_in_sync(updated, presets_map))

        updated_again, changed_again = preset_sync.sync_script_text(updated, presets_map)
        self.assertFalse(changed_again)
        self.assertEqual(updated, updated_again)

    def test_header_injection_with_and_without_api_directive(self):
        _, presets_map = preset_sync.load_saved_presets(self.configs_file)

        with_api = "\n//@api-1.0\n// Sample script\npipeline.run({ configuration: pipeline.configuration });\n"
        injected, changed = preset_sync.inject_header_into_script_text(with_api, presets_map)
        self.assertTrue(changed)
        self.assertTrue(injected.lstrip().startswith("//@api-1.0"))
        self.assertIn(preset_sync.MARKER_START, injected)
        self.assertIn("function loadPreset(name, overrides = {})", injected)
        self.assertIn("Object.assign({}, pipeline.configuration, preset, overrides)", injected)
        self.assertIn("// Sample script", injected)
        self.assertTrue(preset_sync.script_is_in_sync(injected, presets_map))

        without_api = "const cfg = pipeline.configuration;\n"
        injected2, changed2 = preset_sync.inject_header_into_script_text(without_api, presets_map)
        self.assertTrue(changed2)
        self.assertTrue(injected2.startswith(preset_sync.MARKER_START))
        self.assertIn("const cfg = pipeline.configuration;", injected2)

    def test_discover_scripts_sorted_by_mtime_desc_and_sync_all(self):
        older = self.scripts_dir / "older.js"
        newer = self.scripts_dir / "newer.js"
        unmarked = self.scripts_dir / "unmarked.js"
        ignored = self.scripts_dir / "notes.txt"

        older.write_text(
            f"//@api-1.0\n{preset_sync.MARKER_START}\nconst SAVED_PRESETS = {{}};\n{preset_sync.MARKER_END}\n",
            encoding="utf-8",
        )
        newer.write_text(
            f"//@api-1.0\n{preset_sync.MARKER_START}\nconst SAVED_PRESETS = {{}};\n{preset_sync.MARKER_END}\n",
            encoding="utf-8",
        )
        unmarked.write_text("//@api-1.0\nconsole.log('plain');\n", encoding="utf-8")
        ignored.write_text("ignore me", encoding="utf-8")

        os.utime(older, (1000, 1000))
        os.utime(unmarked, (2000, 2000))
        os.utime(newer, (3000, 3000))

        discovered = preset_sync.discover_scripts(self.scripts_dir)
        self.assertEqual([s["name"] for s in discovered], ["newer.js", "unmarked.js", "older.js"])
        self.assertTrue(discovered[0]["has_markers"])
        self.assertFalse(discovered[0]["in_sync"])
        self.assertFalse(discovered[1]["has_markers"])

        sync_res = preset_sync.sync_all_scripts(
            self.scripts_dir,
            self.configs_file,
            shoots_file=self.cfg_dir / "shoots.json",
        )
        self.assertTrue(sync_res["ok"])
        self.assertEqual(set(sync_res["updated"]), {"newer.js", "older.js"})
        self.assertEqual(sync_res["unmarked"], ["unmarked.js"])
        self.assertEqual(sync_res["shoots_sync"]["total"], 2)
        self.assertTrue(self.state_file.exists())

        discovered_after = {s["name"]: s for s in preset_sync.discover_scripts(self.scripts_dir)}
        self.assertTrue(discovered_after["newer.js"]["in_sync"])
        self.assertTrue(discovered_after["older.js"]["in_sync"])
        self.assertFalse(discovered_after["unmarked.js"]["in_sync"])

    def test_launchagent_plist_watches_models_parent_directory(self):
        plist_data = preset_sync.build_launchagent_plist(
            configs_path=self.configs_file,
            scripts_dir=self.scripts_dir,
        )
        self.assertEqual(plist_data["Label"], preset_sync.LAUNCHAGENT_LABEL)
        self.assertEqual(plist_data["WatchPaths"], [str(self.models_dir)])
        self.assertNotIn(str(self.configs_file), plist_data["WatchPaths"])
        self.assertIn("--sync-all", plist_data["ProgramArguments"])
        self.assertIn("--quiet", plist_data["ProgramArguments"])
        self.assertEqual(plist_data["EnvironmentVariables"]["CUSTOM_CONFIGS_PATH"], str(self.configs_file))

        install_res = preset_sync.install_launchagent(
            configs_path=self.configs_file,
            scripts_dir=self.scripts_dir,
            plist_path=self.plist_path,
            run_launchctl=False,
        )
        self.assertTrue(install_res["installed"])
        self.assertTrue(self.plist_path.exists())
        parsed = plistlib.loads(self.plist_path.read_bytes())
        self.assertEqual(parsed["WatchPaths"], [str(self.models_dir)])

        status = preset_sync.get_launchagent_status(self.plist_path)
        self.assertTrue(status["installed"])

        preset_sync.uninstall_launchagent(self.plist_path, run_launchctl=False)
        self.assertFalse(self.plist_path.exists())

    def test_alfred_script_filter_views_and_actions(self):
        target_script = self.scripts_dir / "Character Generator.js"
        target_script.write_text("//@api-1.0\nconsole.log('char');\n", encoding="utf-8")

        # Dashboard view
        dash = list_preset_sync.build_items("")
        self.assertEqual(len(dash), 6)
        self.assertIn("Sync All Marked Scripts", dash[0]["title"])
        self.assertIn("Draw Things Scripts (1 found)", dash[1]["title"])
        self.assertIn("Saved Draw Things Presets (2 presets)", dash[2]["title"])

        # Scripts view
        scripts_items = list_preset_sync.build_items("scripts")
        self.assertTrue(any("Character Generator.js" in i["title"] for i in scripts_items))
        script_item = scripts_items[0]
        self.assertIn("cmd", script_item["mods"])
        self.assertIn("alt", script_item["mods"])
        self.assertIn("ctrl", script_item["mods"])

        # Presets view & Large Type
        preset_items = list_preset_sync.build_items("presets flux")
        self.assertTrue(any("Flux Dev Portrait" in i["title"] for i in preset_items))
        flux_item = preset_items[0]
        self.assertIn("largetype", flux_item["text"])
        self.assertIn("flux_1_dev_q8p.ckpt", flux_item["text"]["largetype"])

        # Paths view & path override query
        paths_items = list_preset_sync.build_items("paths")
        self.assertTrue(any("Presets File" in i["title"] for i in paths_items))
        override_items = list_preset_sync.build_items(f"paths configs {self.models_dir}")
        self.assertEqual(json.loads(override_items[0]["arg"])["action"], "set_sync_path")

        # Quick search
        quick_items = list_preset_sync.build_items("portrait")
        self.assertTrue(any("Flux Dev Portrait" in i["title"] for i in quick_items))

        # Missing configs warning
        self.configs_file.unlink()
        dash_missing = list_preset_sync.build_items("")
        self.assertIn("Not Ready", dash_missing[0]["title"])

    def test_sync_action_handlers(self):
        target_script = self.scripts_dir / "MyScript.js"
        target_script.write_text("//@api-1.0\nconsole.log('ok');\n", encoding="utf-8")

        copied_texts = []

        def fake_copy(text: str):
            copied_texts.append(text)
            return True, ""

        with mock.patch.object(sync_action, "copy_text_to_clipboard", side_effect=fake_copy), \
             mock.patch.object(sync_action.sys, "platform", "linux"):
            # Inject + sync + copy to clipboard
            msg1 = sync_action.handle_action(
                {
                    "action": "sync_script",
                    "script_path": str(target_script),
                    "inject_if_missing": True,
                    "copy_to_clipboard": True,
                }
            )
            self.assertIn("Injected header & synced", msg1)
            self.assertIn("copied script to clipboard", msg1)
            self.assertEqual(len(copied_texts), 1)
            self.assertIn("Flux Dev Portrait", copied_texts[0])

            # Sync all
            msg2 = sync_action.handle_action({"action": "sync_all"})
            self.assertIn("Synced 2 presets", msg2)

            # Copy populated and empty headers
            msg3 = sync_action.handle_action({"action": "copy_header", "populated": True})
            self.assertIn("2 presets", msg3)
            msg4 = sync_action.handle_action({"action": "copy_header", "populated": False})
            self.assertIn("empty", msg4.lower())

            # Copy preset snippet and raw JSON
            msg5 = sync_action.handle_action({"action": "copy_preset_snippet", "name": "Flux Dev Portrait"})
            self.assertIn("loadPreset", msg5)
            self.assertIn('loadPreset("Flux Dev Portrait")', copied_texts[-1])

            msg6 = sync_action.handle_action({"action": "copy_preset_json", "name": "Flux Dev Portrait"})
            self.assertIn("Copied JSON", msg6)
            self.assertEqual(json.loads(copied_texts[-1])["model"], "flux_1_dev_q8p.ckpt")

            # Import preset to Shoot Types
            msg7 = sync_action.handle_action({"action": "import_preset_to_shoot", "name": "Flux Dev Portrait"})
            self.assertIn("Imported preset", msg7)
            all_shoot_names = [s["name"] for s in shoots.get_all_shoots()]
            self.assertIn("Flux Dev Portrait", all_shoot_names)

            # Toggle watcher on & off
            msg8 = sync_action.handle_action({"action": "toggle_watcher"})
            self.assertIn("Enabled", msg8)
            self.assertTrue(self.plist_path.exists())

            # Set sync path & verify installed watcher updates
            new_models = self.root / "ExternalModels"
            new_models.mkdir()
            msg9 = sync_action.handle_action(
                {"action": "set_sync_path", "key": "custom_configs_path", "value": str(new_models)}
            )
            self.assertIn("Updated Presets path", msg9)
            updated_plist = plistlib.loads(self.plist_path.read_bytes())
            self.assertEqual(updated_plist["WatchPaths"], [str(new_models)])

            msg10 = sync_action.handle_action({"action": "toggle_watcher"})
            self.assertIn("Disabled", msg10)
            self.assertFalse(self.plist_path.exists())

    def test_config_dashboard_includes_sync_status_item(self):
        with mock.patch.object(sys, "argv", ["config.py"]), \
             mock.patch("builtins.print") as mock_print:
            dt_config.main()
        output = json.loads(mock_print.call_args[0][0])
        titles = [item["title"] for item in output["items"]]
        self.assertTrue(any("dt:sync" in t for t in titles))

    def test_info_plist_and_packaged_workflow_bundle(self):
        plist = plistlib.loads((REPO_ROOT / "info.plist").read_bytes())
        self.assertEqual(plist["version"], "2.1.0")
        uids = {obj["uid"]: obj for obj in plist["objects"]}
        self.assertIn("50000000-0000-0000-0000-000000000000", uids)
        self.assertIn("51111111-1111-1111-1111-111111111111", uids)
        self.assertIn("52222222-2222-2222-2222-222222222222", uids)
        self.assertEqual(uids["51111111-1111-1111-1111-111111111111"]["config"]["keyword"], "dt:sync")

        vars_list = {cfg["variable"] for cfg in plist["userconfigurationconfig"]}
        self.assertIn("CUSTOM_CONFIGS_PATH", vars_list)
        self.assertIn("DRAWTHINGS_SCRIPTS_DIR", vars_list)

        bundle_path = REPO_ROOT / "DrawThings.alfredworkflow"
        self.assertTrue(bundle_path.exists())
        with zipfile.ZipFile(bundle_path, "r") as zf:
            names = set(zf.namelist())
            for expected in (
                "info.plist",
                "icon.png",
                "src/helpers.py",
                "src/preset_sync.py",
                "src/list_preset_sync.py",
                "src/sync_action.py",
            ):
                self.assertIn(expected, names)
            bundled_plist = plistlib.loads(zf.read("info.plist"))
            self.assertEqual(bundled_plist["version"], "2.1.0")

    def test_sync_shoots_from_presets_preserves_manual_and_updates(self):
        shoots_path = self.cfg_dir / "shoots.json"
        manual_shoot = {
            "id": "my_manual_shoot",
            "name": "My Manual Shoot",
            "model": "z_image_turbo_1.0_q8p.ckpt",
            "lora": "none",
            "lora_weight": 1.0,
            "steps": 8,
            "width": 1024,
            "height": 1024,
            "cfg": 1.0,
            "is_builtin": False,
        }
        shoots.save_custom_shoots([manual_shoot], shoots_file=shoots_path)

        presets_v1 = {
            "Multi LoRA Editorial": {
                "model": "krea_2_turbo_q8p.ckpt",
                "width": 768,
                "height": 1024,
                "steps": 10,
                "guidanceScale": 2.4,
                "shift": 4.5,
                "sampler": 10,
                "loras": [
                    {"file": "canon_krea2_lora_f16.ckpt", "weight": 1.03, "mode": "all"},
                    {"file": "mystic_krea2_v2_lora_f16.ckpt", "weight": 0.85, "mode": "all"},
                ],
            },
            "Old Preset": {
                "model": "moss_image_base_i8x.ckpt",
                "width": 1024,
                "height": 1024,
                "steps": 8,
                "guidanceScale": 3.0,
                "loras": [],
            },
        }
        res1 = shoots.sync_shoots_from_presets(presets_v1, shoots_file=shoots_path)
        self.assertEqual(set(res1["added"]), {"Multi LoRA Editorial", "Old Preset"})
        self.assertEqual(res1["total"], 2)

        loaded = shoots.load_custom_shoots(shoots_path)
        by_id = {s["id"]: s for s in loaded}
        self.assertIn("my_manual_shoot", by_id)
        self.assertIn("dt_multi_lora_editorial", by_id)
        synced = by_id["dt_multi_lora_editorial"]
        self.assertEqual(synced["cfg"], 2.4)
        self.assertEqual(synced["shift"], 4.5)
        self.assertEqual(len(synced["loras"]), 2)
        self.assertEqual(synced["lora"], "canon_krea2_lora_f16.ckpt")

        # Update one preset and remove Old Preset; manual shoot must remain untouched
        presets_v2 = {
            "Multi LoRA Editorial": {
                **presets_v1["Multi LoRA Editorial"],
                "steps": 14,
            }
        }
        res2 = shoots.sync_shoots_from_presets(presets_v2, shoots_file=shoots_path)
        self.assertEqual(res2["updated"], ["Multi LoRA Editorial"])
        self.assertEqual(res2["removed"], ["Old Preset"])
        self.assertEqual(res2["total"], 1)

        loaded2 = {s["id"]: s for s in shoots.load_custom_shoots(shoots_path)}
        self.assertIn("my_manual_shoot", loaded2)
        self.assertNotIn("dt_old_preset", loaded2)
        self.assertEqual(loaded2["dt_multi_lora_editorial"]["steps"], 14)

    def test_generate_parse_prompt_args_with_synced_multi_lora_shoot(self):
        shoots_path = self.cfg_dir / "shoots.json"
        shoots.sync_shoots_from_presets(
            {
                "Krea Multi": {
                    "model": "krea_2_turbo_q8p.ckpt",
                    "width": 832,
                    "height": 704,
                    "steps": 8,
                    "guidanceScale": 1.2,
                    "shift": 4.69,
                    "loras": [
                        {"file": "canon_krea2_lora_f16.ckpt", "weight": 1.03},
                        {"file": "ultrabres_lora_f16.ckpt", "weight": 0.99},
                    ],
                }
            },
            shoots_file=shoots_path,
        )
        cfg = helpers.load_config()
        params = generate.parse_prompt_args("--shoot dt_krea_multi editorial portrait", cfg)
        self.assertEqual(params["prompt"], "editorial portrait")
        self.assertEqual(params["model"], "krea_2_turbo_q8p.ckpt")
        self.assertEqual(params["width"], 832)
        self.assertEqual(params["height"], 704)
        self.assertEqual(params["cfg"], 1.2)
        self.assertEqual(params["shift"], 4.69)
        self.assertEqual(len(params["loras"]), 2)
        self.assertEqual(params["loras"][1]["file"], "ultrabres_lora_f16.ckpt")


if __name__ == "__main__":
    unittest.main()
