from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_yaml(file_path: Path) -> dict[str, Any]:
    with file_path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid config structure in {file_path}")
    return data


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_yaml_with_local_override(base_file_path: Path) -> dict[str, Any]:
    base_data = load_yaml(base_file_path)
    local_file = base_file_path.with_name(base_file_path.stem + ".local.yaml")
    if not local_file.exists():
        return base_data

    local_data = load_yaml(local_file)
    return _deep_merge(base_data, local_data)


def load_project_configs(project_root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    config_dir = project_root / "config"
    sources_config = load_yaml_with_local_override(config_dir / "sources.yaml")
    role_config = load_yaml_with_local_override(config_dir / "target-role.yaml")
    profile_config = load_yaml_with_local_override(config_dir / "master_profile.yaml")
    return sources_config, role_config, profile_config
