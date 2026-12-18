"""Module for miscellaneous utility functions."""

import re

import bpy  # type: ignore  # pylint: disable=import-error

from ..context import AnimationContext, get_animation_context


def init_log(log_file: str, ctx: AnimationContext, enabled: bool = True) -> None:
    """Enable logging and open the log file (overwritten). Does nothing if disabled."""
    ctx.log_enabled = enabled
    if not enabled:
        return
    ctx.f_log = open(  # pylint: disable=consider-using-with
        log_file, "w+", encoding="utf-8"
    )


def w_log(to_log: str, ctx: AnimationContext | None = None) -> None:
    """Write to screen and log.

    Args:
        to_log: Message to log
        ctx: Animation context (optional, uses get_animation_context() if not provided)
    """
    if ctx is None:
        ctx = get_animation_context()
    if not ctx.log_enabled:
        return
    print(to_log)
    if ctx.f_log is not None:
        ctx.f_log.write(to_log + "\n")


def end_log(ctx: AnimationContext) -> None:
    """Close log file."""
    if ctx.f_log is not None:
        ctx.f_log.close()
        ctx.f_log = None


def parse_range_from_tracks(range_str: str, ctx: AnimationContext | None = None) -> tuple:
    """
    Parse a range string and return track selection data.

    Args:
        range_str: Range string (e.g., "1-5,7,10-12" or "*")
        ctx: Animation context (optional, uses get_animation_context() if not provided)

    Returns:
        tuple: (selected_tracks, note_min, note_max, octave_count,
                effective_track_count, tracks_color)

    Example:
        "1-5,7,10-12" -> [1, 2, 3, 4, 5, 7, 10, 11, 12]
    """

    def max_gap_values(n: int, start: float = 0.02, end: float = 1) -> list:
        """
        Return n values between start and end with maximized gaps.

        Arranges values so that the gap between consecutive values
        is maximized.
        """
        if n < 1:
            raise ValueError("n must be a positive integer")
        if n == 1:
            return [(start + end) / 2]

        step = (end - start) / (n - 1)
        sorted_values = [start + i * step for i in range(n)]

        result = []
        mid_index = len(sorted_values) // 2
        result.append(sorted_values.pop(mid_index))

        toggle = True
        while sorted_values:
            if toggle:
                result.append(sorted_values.pop(0))
            else:
                result.append(sorted_values.pop(-1))
            toggle = not toggle

        return result

    if ctx is None:
        ctx = get_animation_context()

    tracks = ctx.tracks
    w_log(f"Track filter used = {range_str}", ctx)

    range_str = range_str.strip()
    if not range_str:
        raise ValueError("Track selection is empty (use '*' for all tracks)")

    numbers = set()
    if range_str == "*":
        numbers = set(range(len(tracks)))
    else:
        for segment in range_str.split(","):
            segment = segment.strip()
            if not segment:
                continue  # tolerate "1,,3" or a trailing comma
            match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", segment)
            if match:
                start, end = sorted(map(int, match.groups()))
                numbers.update(range(start, end + 1))
            elif segment.isdigit():
                numbers.add(int(segment))
            else:
                raise ValueError(
                    f"Invalid track selection '{segment}' (expected e.g. '0-5,7,9-12' or '*')"
                )

    note_min = 1000
    note_max = 0
    effective_track_count = 0
    tracks_selected = ""
    list_of_selected_tracks = []
    for track_index, track in enumerate(tracks):
        if track_index not in numbers:
            continue

        effective_track_count += 1
        tracks_selected += f"{track_index},"
        list_of_selected_tracks.append(track_index)
        note_min = min(note_min, track.min_note)
        note_max = max(note_max, track.max_note)

    if effective_track_count == 0:
        raise ValueError(
            f"Track selection '{range_str}' matches no track "
            f"(available tracks: 0-{len(tracks) - 1})"
        )

    tracks_selected = tracks_selected[:-1]
    w_log(f"Track selected are = {tracks_selected}", ctx)

    octave_count = (note_max // 12) - (note_min // 12) + 1

    tracks_color = max_gap_values(effective_track_count, start=0.02, end=1)

    return (
        list_of_selected_tracks,
        note_min,
        note_max,
        octave_count,
        effective_track_count,
        tracks_color,
    )


def color_from_note_number(note_number: int) -> float:
    """Define color from note number when sharp (black) or flat (white)."""
    if note_number in {1, 3, 6, 8, 10}:
        return 0.001  # Black note (almost)
    return 0.01  # White note



def extract_octave_and_note(note_number: int) -> tuple:
    """Retrieve octave and note_number from note number (0-127)."""
    octave = note_number // 12
    note_num = note_number % 12
    return octave, note_num


def create_compositor_nodes() -> None:
    """Create a compact compositor node group with glare connected."""
    group_name = "My new comp"

    if group_name in bpy.data.node_groups:
        node_tree = bpy.data.node_groups[group_name]
        bpy.data.node_groups.remove(node_tree, do_unlink=True)
    node_tree = bpy.data.node_groups.new(group_name, "CompositorNodeTree")

    bpy.context.scene.compositing_node_group = node_tree

    if "Image" not in node_tree.interface.items_tree:
        node_tree.interface.new_socket(
            name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
        )

    rlayers = node_tree.nodes.new(type="CompositorNodeRLayers")
    rlayers.location = (0, 0)

    glare_node = node_tree.nodes.new(type="CompositorNodeGlare")
    glare_node.location = (300, 0)
    glare_node.inputs["Type"].default_value = "Bloom"
    glare_node.inputs["Quality"].default_value = "Medium"
    glare_node.inputs["Strength"].default_value = 2.0
    glare_node.inputs["Size"].default_value = 1.0

    group_output = node_tree.nodes.new(type="NodeGroupOutput")
    group_output.location = (600, 0)

    links = node_tree.links
    links.new(rlayers.outputs.get("Image"), glare_node.inputs.get("Image"))
    links.new(glare_node.outputs.get("Image"), group_output.inputs.get("Image"))

    bpy.context.space_data.shading.use_compositor = "ALWAYS"


def set_blender_units(unit_scale: float = 0.01, length_unit: str = "CENTIMETERS") -> None:
    """Define blender unit system."""
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.system_rotation = "DEGREES"
    bpy.context.scene.unit_settings.length_unit = length_unit
    bpy.context.scene.unit_settings.scale_length = unit_scale

    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.overlay.grid_scale = 0.01
                    space.clip_end = 10000.0
                    break


def determine_global_ranges(ctx: AnimationContext) -> tuple:
    """Calculate global note and time ranges across all tracks."""
    stats = {
        "note_min": 1000,
        "note_max": 0,
        "time_min": 1000,
        "time_max": 0,
        "note_mid_range": 0,
    }

    if not ctx.tracks:
        raise ValueError("No track with notes to animate")

    for track in ctx.tracks:
        stats.update(
            {
                "note_min": min(stats["note_min"], track.min_note),
                "note_max": max(stats["note_max"], track.max_note),
                "time_min": min(stats["time_min"], track.notes[0].time_on),
                "time_max": max(stats["time_max"], track.notes[-1].time_off),
            }
        )

    stats["note_mid_range"] = stats["note_min"] + (
        stats["note_max"] - stats["note_min"]
    ) / 2

    log_messages = (
        f"Note range: {stats['note_min']} to {stats['note_max']} "
        f"(mid: {stats['note_mid_range']})\n"
        f"Time range: {stats['time_min']:.2f}s to {stats['time_max']:.2f}s"
    )
    w_log(log_messages, ctx)

    return (
        stats["note_min"],
        stats["note_max"],
        stats["time_min"],
        stats["time_max"],
        stats["note_mid_range"],
    )


def load_audio(audio_path_str: str) -> None:
    """
    Load audio file into the VSE, removing any existing sound strips.

    Args:
        audio_path_str: Path to the audio file to load
    """
    scene = bpy.context.scene

    if scene.sequence_editor is None:
        scene.sequence_editor_create()

    seq_editor = scene.sequence_editor
    if seq_editor is None:
        print("Error: sequence_editor could not be created.")
        return

    for strip in list(seq_editor.strips_all):
        if strip.type == "SOUND":
            seq_editor.strips.remove(strip)

    seq_editor.strips.new_sound(
        name="Audio", filepath=audio_path_str, channel=1, frame_start=0
    )

    w_log(f"Audio file loaded into VSE: {audio_path_str}")
