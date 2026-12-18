"""Main panel for M2V (MIDI to Visuals) addon implementation.

This class creates and manages the main panel interface for the MIDI to Visuals
(M2V) addon extension in Blender.
"""

import os
import tomllib
from typing import ClassVar

import bpy  # type: ignore  # pylint: disable=import-error
from bpy_extras.io_utils import ImportHelper  # type: ignore  # pylint: disable=import-error

def _read_version() -> str:
    """Read the add-on version from blender_manifest.toml (single source of truth)."""
    manifest = os.path.join(os.path.dirname(os.path.dirname(__file__)), "blender_manifest.toml")
    try:
        with open(manifest, "rb") as f:
            return tomllib.load(f).get("version", "?")
    except (OSError, tomllib.TOMLDecodeError):
        return "?"


M2V_VERSION = _read_version()

ANIMATION_STYLES = {
    "barGraph": [
        ("ZSCALE", "Z-Scale", "Scale on Z axis"),
        ("B2R_LIGHT", "Blue to Red Light", "Color gradient from blue to red"),
        ("MULTILIGHT", "Multi light", "Light colors are same as base colors"),
    ],
    "stripNotes": [
        ("ZSCALE", "Z-Scale", "Scale on Z axis"),
        ("B2R_LIGHT", "Blue to Red Light", "Color gradient from blue to red"),
        ("MULTILIGHT", "Multi light", "Light colors are same as base colors"),
    ],
    "waterFall": [
        ("ZSCALE", "Z-Scale", "Scale on Z axis"),
        ("B2R_LIGHT", "Blue to Red Light", "Color gradient from blue to red"),
        ("MULTILIGHT", "Multi light", "Light colors are same as base colors"),
    ],
    "lightShow": [
        ("EEVEE", "EEVEE rendering", "For EEVEE rendering"),
        ("CYCLE", "Cycle rendering", "For CYCLES rendering"),
    ],
    "fountain": [
        ("FOUNTAIN", "fountain mode", "fountain mode"),
    ],
    "fireworksV1": [
        ("SPREAD", "spread mode", "spread mode"),
    ],
    "fireworksV2": [
        ("SPREAD", "spread mode", "spread mode"),
    ],
}


def get_animation_styles(_self, context):
    """Return the list of styles based on the current animation type."""
    m2b = context.scene.m2b
    current_type = m2b.animation_type
    return ANIMATION_STYLES.get(current_type, [])


def update_animation_style(_self, context):
    """Callback to update animation style from type."""
    m2b = context.scene.m2b
    current_type = m2b.animation_type
    styles = ANIMATION_STYLES.get(current_type, [])

    if styles and m2b.animation_style not in [style[0] for style in styles]:
        m2b.animation_style = styles[0][0]


def update_midi_file(_self, context):
    """Callback to update midi file."""
    m2b = context.scene.m2b
    current_midi_file = bpy.path.abspath(m2b.midi_file)
    name_without_ext = os.path.splitext(current_midi_file)[0]
    current_audio_file = name_without_ext + ".mp3"
    if os.path.exists(current_audio_file):
        m2b.audio_file = current_audio_file
    else:
        m2b.audio_file = ""


class M2V_Properties(bpy.types.PropertyGroup):  # pylint: disable=invalid-name
    """Properties for M2V add-on."""

    midi_file: bpy.props.StringProperty(
        name="MIDI File",
        description="Path to MIDI file",
        default="",
        subtype="FILE_PATH",
        update=update_midi_file,
    )

    audio_file: bpy.props.StringProperty(
        name="Audio File",
        description="Path to audio file for synchronization",
        default="",
        subtype="FILE_PATH",
    )

    animation_type: bpy.props.EnumProperty(
        name="Type",
        description="Type of animation to generate",
        items=[
            ("barGraph", "Bar Graph", "Bar graph visualization"),
            ("stripNotes", "Strip Notes", "Strip notes visualization"),
            ("waterFall", "Waterfall", "Waterfall visualization"),
            ("fireworksV1", "Fireworks V1", "Fireworks version 1"),
            ("fireworksV2", "Fireworks V2", "Fireworks version 2"),
            ("fountain", "Fountain", "Fountain visualization"),
            ("lightShow", "Light Show", "Light show visualization"),
        ],
        default="barGraph",
        update=update_animation_style,
    )

    animation_style: bpy.props.EnumProperty(
        items=get_animation_styles, name="Style", description="Animation style"
    )

    track_mask: bpy.props.StringProperty(
        name="Track Selection",
        description="Track selection pattern (e.g. '0-5,7,9-12' or '*')",
        default="*",
    )

    generate_log: bpy.props.BoolProperty(
        name="Generate Log",
        description="Write a log to the console and to a .log file next to the MIDI file",
        default=False,
    )


class OT_OpenMidiFile(bpy.types.Operator, ImportHelper):  # pylint: disable=invalid-name
    """Open MIDI File operator."""

    bl_idname = "wm.open_midi_file"
    bl_label = "Open MIDI File"
    bl_options: ClassVar = {"REGISTER", "UNDO"}

    filter_glob: bpy.props.StringProperty(default="*.mid", options={"HIDDEN"})

    def execute(self, context):
        """Execute the open file dialog."""
        m2b = context.scene.m2b
        m2b.midi_file = self.filepath  # pylint: disable=no-member
        return {"FINISHED"}


class M2V_PT_MainPanel(bpy.types.Panel):  # pylint: disable=invalid-name
    """Main panel for M2V (MIDI to Blender) addon.

    This panel provides the main interface for the MIDI to Blender animation
    generator. Located in the 3D View's sidebar under the 'M2V' category.
    """

    bl_label = f"M2V - MIDI to Visuals v{M2V_VERSION}"
    bl_idname = "M2V_PT_MainPanel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "M2V"

    def draw(self, context):
        """Draw the main M2V panel layout in Blender."""
        layout = self.layout
        m2b = context.scene.m2b

        box = layout.box()
        box.label(text="MIDI File:")
        box.operator("wm.open_midi_file")
        box.prop(m2b, "audio_file")

        box = layout.box()
        box.prop(m2b, "animation_type")
        box.prop(m2b, "animation_style")
        box.prop(m2b, "track_mask")
        box.prop(m2b, "generate_log")

        row = layout.row()
        row.scale_y = 2.0
        row.operator("scene.m2v_generate_animation")
