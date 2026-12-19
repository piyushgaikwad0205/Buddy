"""Curated 3D Scene & Composite Asset Catalog for the Buddy Canvas Design Intelligence Layer.

All entries are pure validated AppSpec component data (zero arbitrary JS).
"""

from __future__ import annotations

from typing import Any


def _ion_lattice_nacl(center: list[float] | None = None) -> list[dict[str, Any]]:
    """Build a 2x2x2 alternating Na+ (purple) / Cl- (green) ionic crystal lattice."""
    cx, cy, cz = center or [1.8, -0.1, 0.0]
    spacing = 0.56
    objects: list[dict[str, Any]] = []
    idx = 0
    for ix in (-0.5, 0.5):
        for iy in (-0.5, 0.5):
            for iz in (-0.5, 0.5):
                is_sodium = (int(ix + 0.5) + int(iy + 0.5) + int(iz + 0.5)) % 2 == 0
                idx += 1
                objects.append(
                    {
                        "id": f"nacl_{'na' if is_sodium else 'cl'}_{idx}",
                        "name": f"{'Na+ Ion' if is_sodium else 'Cl- Ion'} {idx}",
                        "geometry": "sphere",
                        "color": "#8b5cf6" if is_sodium else "#22c55e",
                        "position": [
                            round(cx + ix * spacing, 3),
                            round(cy + iy * spacing, 3),
                            round(cz + iz * spacing, 3),
                        ],
                        "rotation": [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0, 1.0],
                        "args": [0.16 if is_sodium else 0.24, 24, 24],
                        "animation_property": "dissolve",
                        "animation_axis": "y",
                        "ion_charge": 1 if is_sodium else -1,
                    }
                )
    return objects


SCENE_3D_PRESETS: dict[str, dict[str, Any]] = {
    "ionic_crystal_nacl": {
        "label": "NaCl Ionic Crystal (Dissolving Lattice)",
        "group_animation": "vibration",
        "objects": _ion_lattice_nacl([1.9, 0.0, 0.0]),
        "default_parameters": [
            {
                "name": "nacl_concentration",
                "label": "NaCl Concentration / Dissolution",
                "min_val": 0.0,
                "max_val": 2.0,
                "step": 0.05,
                "default_val": 0.8,
                "unit": "M",
            }
        ],
    },
    "molecule_h2o": {
        "label": "Water Molecule (H2O)",
        "group_animation": "vibration",
        "objects": [
            {
                "id": "oxygen_atom",
                "name": "Oxygen (O)",
                "geometry": "sphere",
                "color": "#ef4444",
                "position": [0.0, 0.0, 0.0],
                "rotation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0],
                "args": [0.5, 32, 32],
                "animation_property": "none",
                "animation_axis": "y",
            },
            {
                "id": "hydrogen_1",
                "name": "Hydrogen (H1)",
                "geometry": "sphere",
                "color": "#e2e8f0",
                "position": [0.95, 0.72, 0.0],
                "rotation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0],
                "args": [0.3, 32, 32],
                "animation_property": "bond_h1",
                "animation_axis": "z",
            },
            {
                "id": "hydrogen_2",
                "name": "Hydrogen (H2)",
                "geometry": "sphere",
                "color": "#e2e8f0",
                "position": [-0.95, 0.72, 0.0],
                "rotation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0],
                "args": [0.3, 32, 32],
                "animation_property": "bond_h2",
                "animation_axis": "z",
            },
            {
                "id": "bond_1",
                "name": "O-H Bond 1",
                "geometry": "cylinder",
                "color": "#94a3b8",
                "position": [0.47, 0.36, 0.0],
                "rotation": [0.0, 0.0, -0.92],
                "scale": [1.0, 1.0, 1.0],
                "args": [0.07, 0.07, 1.15, 16],
                "animation_property": "bond_cyl_1",
                "animation_axis": "z",
            },
            {
                "id": "bond_2",
                "name": "O-H Bond 2",
                "geometry": "cylinder",
                "color": "#94a3b8",
                "position": [-0.47, 0.36, 0.0],
                "rotation": [0.0, 0.0, 0.92],
                "scale": [1.0, 1.0, 1.0],
                "args": [0.07, 0.07, 1.15, 16],
                "animation_property": "bond_cyl_2",
                "animation_axis": "z",
            },
        ],
    },
}


def resolve_catalog_preset(text: str) -> str | None:
    """Match a user mutation instruction against curated multi-part 3D presets."""
    lower = text.lower()
    if any(k in lower for k in ("nacl", "sodium chloride", "salt crystal", "ionic", "table salt")):
        return "ionic_crystal_nacl"
    return None
