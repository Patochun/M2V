###############################################################################
#                                MIDI Module                                  #
###############################################################################
"""
MIDI module imported from https://github.com/JacquesLucke/animation_nodes
This part are written by Omar Emara and licensed under the GPLv3 license.
I was the initiator and participated in the implementation of the MIDI module in Animation Nodes
Additions:
    added noteMin & noteMax in track object
    added notes_used in track object
    added track, only if it contains notes in tracks
    added trackIndexUsed vs trackIndex
Somes Fix:
    decode("latin-1") instead of decode("utf-8")
TODO:
    snake_case
"""

import mmap
import os
import struct
from dataclasses import dataclass, field
from os import SEEK_CUR


def evaluate_envelope(time, time_on, time_off, attack_time, attack_interpolation,
    decay_time, decay_interpolation, sustain_level):
    """
    find either point in time for envelope or where in envelope the time_off happened
    """
    relative_time = min(time, time_off) - time_on

    if relative_time <= 0.0:
        return 0.0

    if relative_time < attack_time:
        return attack_interpolation(relative_time / attack_time)

    relative_time = relative_time - attack_time

    if relative_time < decay_time:
        decay_normalized = decay_interpolation(1 - relative_time / decay_time)
        return decay_normalized * (1 - sustain_level) + sustain_level

    return sustain_level

@dataclass
class MIDINote:
    """
    This class stores essential MIDI note data and provides functionality to evaluate
    the note's envelope value at a given time.
    Attributes:
        channel (int): MIDI channel number (0-15)
        note_number (int): MIDI note number (0-127)
        time_on (float): Time when note was pressed/started in seconds
        time_off (float): Time when note was released/ended in seconds
        velocity (float): Note velocity/loudness (0.0-1.0)
    """
    channel: int = 0
    note_number: int = 0
    time_on: float = 0
    time_off: float = 0
    velocity: float = 0

    def evaluate(self, time, attack_time, attack_interpolation, decay_time, decay_interpolation,
        sustain_level, release_time, release_interpolation, velocity_sensitivity):
        """
        Evaluates the ADSR (Attack, Decay, Sustain, Release) envelope at a given time.
        Parameters:
            time (float): Current time to evaluate the envelope at
            attack_time (float): Duration of the attack phase
            attack_interpolation (callable): Interpolation function for attack phase
            decay_time (float): Duration of the decay phase
            decay_interpolation (callable): Interpolation function for decay phase
            sustain_level (float): Level at which the envelope sustains
            release_time (float): Duration of the release phase
            release_interpolation (callable): Interpolation function for release phase
            velocity_sensitivity (float): Value between 0 and 1 indicating how much
            the velocity affects the envelope (0 = no effect, 1 = full effect)
        Returns:
            float: The calculated envelope value at the given time,
            incorporating velocity sensitivity
        """
        value = evaluate_envelope(time, self.time_on, self.time_off, attack_time,
                attack_interpolation, decay_time, decay_interpolation, sustain_level)

        if time > self.time_off:
            value = value * release_interpolation(1 - ((time - self.time_off) / release_time))

        # if velocity sensitivity is 25%, then take 75% of envelope
        # and 25% of envelope with velocity
        return (1 - velocity_sensitivity) * value + velocity_sensitivity * self.velocity * value

    def copy(self):
        """
        Create a copy of the MIDINote object.
        Returns:
            MIDINote: A new MIDINote object with the same channel, note number, time on, time off
            and velocity values as the original.
        """
        return MIDINote(self.channel, self.note_number, self.time_on, self.time_off, self.velocity)

@dataclass
class MIDITrackUsed:
    """
    This class holds information about a MIDI track including its index number,
    name, total note count, and a list of used note numbers.
    Attributes:
        track_index (int): The index number of the MIDI track. Defaults to 0.
        name (str): The name of the MIDI track. Defaults to empty string.
        note_count (int): The total number of notes in the track. Defaults to 0.
        notes_used (List[int]): A list containing all unique MIDI note numbers used in this track.
    """
    track_index: int = 0
    name: str = ""
    note_count: int = 0
    notes_used: list[int] = field(default_factory=list)

@dataclass
class MIDITrack:
    """
    This class stores and manages MIDI notes within a track, providing functionality to evaluate
    note values at specific time points based on various envelope parameters.
    Attributes:
        name (str): The name of the MIDI track.
        index (int): The index/number of the MIDI track.
        min_note (int): The lowest note number in the track (defaults to 1000).
        max_note (int): The highest note number in the track (defaults to 0).
        notes (List[MIDINote]): List of MIDI notes contained in the track.
        notes_used (List[int]): List of note numbers that are used in the track.
    """
    name: str = ""
    index: int = 0
    min_note: int = 1000
    max_note: int = 0
    min_velo: int = 127
    max_velo: int = 0
    notes: list[MIDINote] = field(default_factory=list)
    notes_used: list[int] = field(default_factory=list)

    def evaluate(self, time, channel, note_number,
        attack_time, attack_interpolation, decay_time, decay_interpolation, sustain_level,
        release_time, release_interpolation, velocity_sensitivity):
        """
        Evaluates the ADSR envelope for a specific note at a given time point.
        Parameters:
            time (float): Current time point for evaluation
            channel (int): MIDI channel number
            note_number (int): MIDI note number
            attack_time (float): Duration of attack phase in seconds
            attack_interpolation (float): Interpolation curve for attack phase
            decay_time (float): Duration of decay phase in seconds
            decay_interpolation (float): Interpolation curve for decay phase
            sustain_level (float): Amplitude level during sustain phase (0.0 to 1.0)
            release_time (float): Duration of release phase in seconds
            release_interpolation (float): Interpolation curve for release phase
            velocity_sensitivity (float): Sensitivity to MIDI velocity (0.0 to 1.0)
        Returns:
            float: Envelope amplitude value at the given time point (0.0 to 1.0).
                  Returns 0.0 if no matching notes are found.
        Notes:
            The function filters notes by channel and note number, then evaluates the ADSR
            envelope for all matching notes that are active at the given time point.
            Returns the maximum envelope value among all matching notes.
        """
        def note_filter(note):
            return note.channel == channel and note.note_number == note_number
        def time_filter(note):
            return note.time_off + release_time >= time >= note.time_on
        filtered_notes = filter(lambda note: note_filter(note) and time_filter(note), self.notes)
        arguments = (time, attack_time, attack_interpolation, decay_time, decay_interpolation,
            sustain_level, release_time, release_interpolation, velocity_sensitivity)
        return max((note.evaluate(*arguments) for note in filtered_notes), default=0.0)

    def evaluate_all(self, time, channel,
        attack_time, attack_interpolation, decay_time, decay_interpolation, sustain_level,
        release_time, release_interpolation, velocity_sensitivity):
        """
        Evaluates the ADSR envelope for all MIDI notes at a given time point.

        This method calculates the envelope value for each MIDI note (0-127)
        on the specified channel
        at the given time, using the provided ADSR (Attack, Decay, Sustain, Release) parameters.

        Args:
            time (float): The current time point to evaluate
            channel (int): MIDI channel to evaluate notes from
            attack_time (float): Duration of the attack phase in seconds
            attack_interpolation (float): Shape of the attack curve (0-1)
            decay_time (float): Duration of the decay phase in seconds
            decay_interpolation (float): Shape of the decay curve (0-1)
            sustain_level (float): Level during sustain phase (0-1)
            release_time (float): Duration of the release phase in seconds
            release_interpolation (float): Shape of the release curve (0-1)
            velocity_sensitivity (float): How much the note velocity affects the envelope (0-1)

        Returns:
            list[float]: A list of 128 envelope values (0-1), one for each MIDI note number,
                         where each value represents the current amplitude of that note
        """
        def channel_filter(note):
            return note.channel == channel
        def time_filter(note):
            return note.time_off + release_time >= time >= note.time_on
        filtered_notes = list(filter(lambda note: channel_filter(note)
                         and time_filter(note), self.notes))
        arguments = (time, attack_time, attack_interpolation, decay_time, decay_interpolation,
            sustain_level, release_time, release_interpolation, velocity_sensitivity)
        note_values = []
        for i in range(128):
            filtered_by_number_notes = filter(lambda note: note.note_number == i, filtered_notes)
            value = max((note.evaluate(*arguments) for note in filtered_by_number_notes),
                    default=0.0)
            note_values.append(value)
        return note_values

    def copy(self):
        """
        Creates a deep copy of the MIDITrack instance.
        Returns
        -------
        MIDITrack
            A new MIDITrack instance with the same attributes as the original,
            including a deep copy of all its notes.
        """
        return MIDITrack(self.name, self.index, self.min_note, self.max_note, self.min_velo, self.max_velo,
                [n.copy() for n in self.notes])

# Channel events
@dataclass
class NoteOnEvent:
    """
    This class encapsulates MIDI Note On events, which occur when a note starts playing.
    Attributes:
        delta_time (int): The time delay before this event in MIDI ticks
        channel (int): The MIDI channel number (0-15)
        note (int): The MIDI note number (0-127)
        velocity (int): The velocity/loudness of the note (0-127)
    """
    delta_time: int
    channel: int
    note: int
    velocity: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """
        Creates a MIDI note event from a memory map.
        Args:
            delta_time (int): The delta time of the MIDI event.
            channel (int): The MIDI channel number (0-15).
            memory_map (mmap.mmap): Memory map object containing MIDI data.
        Returns:
            MIDINote: A new MIDI note event instance.
        Note:
            This method expects the memory map's current position to be at the start of
            note and velocity bytes. It will advance the memory map position by 2 bytes.
        """
        note = struct.unpack("B", memory_map.read(1))[0]
        velocity = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, note, velocity)

@dataclass
class NoteOffEvent:
    """
    This class encapsulates the properties and parsing logic for MIDI Note Off messages,
    which signal the end of a note being played.
    Attributes:
        delta_time (int): The time delay before this event occurs.
        channel (int): The MIDI channel number (0-15).
        note (int): The MIDI note number (0-127).
        velocity (int): The release velocity of the note (0-127).
    """
    delta_time: int
    channel: int
    note: int
    velocity: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """
        Creates a MIDI note event from a memory map.
        Args:
            delta_time (int): The delta time for this MIDI message
            channel (int): The MIDI channel number (0-15)
            memory_map (mmap.mmap): Memory mapped file object to read from
        Returns:
            MidiMessage: A new MIDI message instance constructed from the memory map data
        Reads 2 bytes from the memory map:
        - First byte: note number (0-127)
        - Second byte: velocity (0-127)
        """
        note = struct.unpack("B", memory_map.read(1))[0]
        velocity = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, note, velocity)

@dataclass
class NotePressureEvent:
    """MIDI event reporting pressure applied to a note."""

    delta_time: int
    channel: int
    note: int
    pressure: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """Parse a note-pressure event from its payload."""
        note = struct.unpack("B", memory_map.read(1))[0]
        pressure = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, note, pressure)

@dataclass
class ControllerEvent:
    """MIDI event reporting a controller value."""

    delta_time: int
    channel: int
    controller: int
    value: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """Parse a controller event from its payload."""
        controller = struct.unpack("B", memory_map.read(1))[0]
        value = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, controller, value)

@dataclass
class ProgramEvent:
    """MIDI event selecting an instrument program."""

    delta_time: int
    channel: int
    program: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """Parse a program event from its payload."""
        program = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, program)

@dataclass
class ChannelPressureEvent:
    """MIDI event reporting channel-wide pressure."""

    delta_time: int
    channel: int
    pressure: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """Parse a channel-pressure event from its payload."""
        pressure = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, pressure)

@dataclass
class PitchBendEvent:
    """MIDI event reporting a pitch-bend value."""

    delta_time: int
    channel: int
    lsb: int
    msb: int

    @classmethod
    def from_memory_map(cls, delta_time, channel, memory_map):
        """Parse a pitch-bend event from its payload."""
        lsb = struct.unpack("B", memory_map.read(1))[0]
        msb = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, channel, lsb, msb)

# Only track events
@dataclass
class SequenceNumberEvent:
    """MIDI meta event identifying a sequence."""

    delta_time: int
    sequence_number: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse a sequence-number meta event."""
        sequence_number = struct.unpack(">H", memory_map.read(2))[0]
        return cls(delta_time, sequence_number)

@dataclass
class TextEvent:
    """MIDI meta event containing arbitrary text."""

    delta_time: int
    text: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a text meta event."""
        text = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, text)

@dataclass
class CopyrightEvent:
    """MIDI meta event containing copyright text."""

    delta_time: int
    copyright: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a copyright meta event."""
        copyright = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, copyright)

@dataclass
class TrackNameEvent:
    """MIDI meta event containing a track name."""

    delta_time: int
    name: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a track-name meta event."""
        name = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, name)

@dataclass
class InstrumentNameEvent:
    """MIDI meta event containing an instrument name."""

    delta_time: int
    name: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse an instrument-name meta event."""
        name = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, name)

@dataclass
class LyricEvent:
    """MIDI meta event containing lyric text."""

    delta_time: int
    lyric: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a lyric meta event."""
        lyric = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, lyric)

@dataclass
class MarkerEvent:
    """MIDI meta event containing a marker."""

    delta_time: int
    marker: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a marker meta event."""
        marker = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, marker)

@dataclass
class CuePointEvent:
    """MIDI meta event containing a cue point."""

    delta_time: int
    cue_point: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a cue-point meta event."""
        cue_point = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, cue_point)

@dataclass
class ProgramNameEvent:
    """MIDI meta event containing a program name."""

    delta_time: int
    name: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a program-name meta event."""
        name = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, name)

@dataclass
class DeviceNameEvent:
    """MIDI meta event containing a device name."""

    delta_time: int
    name: str

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a device-name meta event."""
        name = struct.unpack(f"{length}s", memory_map.read(length))[0].decode("latin-1")
        return cls(delta_time, name)

@dataclass
class MidiChannelPrefixEvent:
    """MIDI meta event assigning a channel prefix to a track."""

    delta_time: int
    prefix: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse a MIDI channel-prefix meta event."""
        prefix = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, prefix)

@dataclass
class MidiPortEvent:
    """MIDI meta event specifying a port."""

    delta_time: int
    port: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse a MIDI port meta event."""
        port = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, port)

@dataclass
class EndOfTrackEvent:
    """MIDI meta event marking the end of a track."""

    delta_time: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, _memory_map):
        """Create an end-of-track event."""
        return cls(delta_time)

@dataclass
class TempoEvent:
    """MIDI meta event specifying the tempo in microseconds per quarter note."""

    delta_time: int
    tempo: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse a tempo meta event."""
        tempo = struct.unpack(">I", b"\x00" + memory_map.read(3))[0]
        return cls(delta_time, tempo)

@dataclass
class SmpteOffsetEvent:
    """MIDI meta event specifying an SMPTE time offset."""

    delta_time: int
    hours: int
    minutes: int
    seconds: int
    fps: int
    fractional_frames: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse an SMPTE offset meta event."""
        hours = struct.unpack("B", memory_map.read(1))[0]
        minutes = struct.unpack("B", memory_map.read(1))[0]
        seconds = struct.unpack("B", memory_map.read(1))[0]
        fps = struct.unpack("B", memory_map.read(1))[0]
        fractional_frames = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, hours, minutes, seconds, fps, fractional_frames)

@dataclass
class TimeSignatureEvent:
    """MIDI meta event specifying a time signature."""

    delta_time: int
    numerator: int
    denominator: int
    clocks_per_click: int
    thirty_second_per_24_clocks: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse a time-signature meta event."""
        numerator = struct.unpack("B", memory_map.read(1))[0]
        denominator = struct.unpack("B", memory_map.read(1))[0]
        clocks_per_click = struct.unpack("B", memory_map.read(1))[0]
        thirty_second_per_24_clocks = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, numerator, denominator, clocks_per_click,
                   thirty_second_per_24_clocks)

@dataclass
class KeySignatureEvent:
    """MIDI meta event specifying a key signature."""

    delta_time: int
    flats_sharps: int
    major_minor: int

    @classmethod
    def from_memory_map(cls, delta_time, _length, memory_map):
        """Parse a key-signature meta event."""
        flats_sharps = struct.unpack("B", memory_map.read(1))[0]
        major_minor = struct.unpack("B", memory_map.read(1))[0]
        return cls(delta_time, flats_sharps, major_minor)

@dataclass
class SequencerEvent:
    """MIDI meta event containing sequencer-specific data."""

    delta_time: int
    data: bytes

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a sequencer-specific meta event."""
        data = struct.unpack(f"{length}s", memory_map.read(length))[0]
        return cls(delta_time, data)

@dataclass
class SysExEvent:
    """MIDI system-exclusive event."""

    delta_time: int
    data: bytes

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse a system-exclusive event payload."""
        data = struct.unpack(f"{length}s", memory_map.read(length))[0]
        return cls(delta_time, data)

@dataclass
class EscapeSequenceEvent:
    """MIDI escape-sequence event."""

    delta_time: int
    data: bytes

    @classmethod
    def from_memory_map(cls, delta_time, length, memory_map):
        """Parse an escape-sequence event payload."""
        data = struct.unpack(f"{length}s", memory_map.read(length))[0]
        return cls(delta_time, data)

# A brief description of the MIDI specification:
# - http://www.somascape.org/midi/tech/spec.html
# A brief description of the MIDI File specification:
# - http://www.somascape.org/midi/tech/mfile.html
# A MIDI Binary Template:
# - https://www.sweetscape.com/010editor/repository/files/MIDI.bt
# A description of Running Status:
# - http://midi.teragonaudio.com/tech/midispec/run.htm

meta_event_by_type = {
    0x00 : SequenceNumberEvent,
    0x01 : TextEvent,
    0x02 : CopyrightEvent,
    0x03 : TrackNameEvent,
    0x04 : InstrumentNameEvent,
    0x05 : LyricEvent,
    0x06 : MarkerEvent,
    0x07 : CuePointEvent,
    0x08 : ProgramNameEvent,
    0x09 : DeviceNameEvent,
    0x20 : MidiChannelPrefixEvent,
    0x21 : MidiPortEvent,
    0x2F : EndOfTrackEvent,
    0x51 : TempoEvent,
    0x54 : SmpteOffsetEvent,
    0x58 : TimeSignatureEvent,
    0x59 : KeySignatureEvent,
    0x7F : SequencerEvent,
}

channel_event_by_status = {
    0x80 : NoteOffEvent,
    0x90 : NoteOnEvent,
    0xA0 : NotePressureEvent,
    0xB0 : ControllerEvent,
    0xC0 : ProgramEvent,
    0xD0 : ChannelPressureEvent,
    0xE0 : PitchBendEvent,
}

def unpack_vlq(memory_map):
    """Read and decode one variable-length quantity from the MIDI stream."""
    total = 0
    while True:
        char = struct.unpack("B", memory_map.read(1))[0]
        total = (total << 7) + (char & 0x7F)
        if not char & 0x80:
            break
    return total

def parse_channel_event(delta_time, status, memory_map):
    """Parse a channel event using its status byte and payload."""
    channel = status & 0xF
    event_class = channel_event_by_status[status & 0xF0]
    event = event_class.from_memory_map(delta_time, channel, memory_map)
    if isinstance(event, NoteOnEvent) and event.velocity == 0:
        return NoteOffEvent(delta_time, channel, event.note, 0)
    return event

@dataclass
class UnknownMetaEvent:
    """Meta event of a type this parser does not handle (payload skipped)."""

    delta_time: int
    event_type: int


def parse_meta_event(delta_time, memory_map):
    """Parse a MIDI meta event and its variable-length payload.

    Known events read their own payload: in real-world files the declared
    length of fixed-size events (end of track, time signature...) is often
    wrong, so it is not trusted for them. Unknown meta types are skipped
    using their declared length.
    """
    event_type = struct.unpack("B", memory_map.read(1))[0]
    length = unpack_vlq(memory_map)
    event_class = meta_event_by_type.get(event_type)
    if event_class is None:
        memory_map.seek(min(memory_map.tell() + length, memory_map.size()))
        return UnknownMetaEvent(delta_time, event_type)
    return event_class.from_memory_map(delta_time, length, memory_map)

def parse_sys_ex_event(delta_time, status, memory_map):
    """Parse a system-exclusive or escape-sequence event."""
    length = unpack_vlq(memory_map)
    if status == 0xF0:
        return SysExEvent.from_memory_map(delta_time, length, memory_map)
    elif status == 0xF7:
        return EscapeSequenceEvent.from_memory_map(delta_time, length, memory_map)

def parse_event(memory_map, parse_state):
    """Parse one MIDI event, honoring the stream's running status.

    Any status byte (meta and SysEx included) becomes the running status.
    This is looser than the spec, but it is what real-world files tested
    with M2V rely on.
    """
    delta_time = unpack_vlq(memory_map)
    status = struct.unpack("B", memory_map.read(1))[0]

    if status & 0x80:
        parse_state.running_status = status
    else:
        # Data byte: reuse previous status (running status)
        memory_map.seek(-1, SEEK_CUR)
        if not parse_state.running_status:
            raise ValueError("data byte without running status")

    running_status = parse_state.running_status
    if running_status == 0xFF:
        return parse_meta_event(delta_time, memory_map)
    if running_status in (0xF0, 0xF7):
        return parse_sys_ex_event(delta_time, running_status, memory_map)
    if running_status >= 0xF0:
        raise ValueError(f"unsupported status byte 0x{running_status:02X}")
    return parse_channel_event(delta_time, running_status, memory_map)

@dataclass
class MidiParseState:
    """Parser state needed to decode MIDI running status."""

    running_status: int = 0

def parse_events(memory_map, declared_end):
    """Read events from a track until its end-of-track marker.

    The declared chunk length is unreliable in real-world files (often too
    short), so reading continues past it. Reading stops at the end of the
    file, or at the declared end if a new track chunk starts there (track
    with a missing end-of-track marker).
    """
    events = []
    parse_state = MidiParseState()
    size = memory_map.size()
    while memory_map.tell() < size:
        pos = memory_map.tell()
        if pos == declared_end and memory_map[pos:pos + 4] == b"MTrk":
            break
        event = parse_event(memory_map, parse_state)
        events.append(event)
        if isinstance(event, EndOfTrackEvent):
            break
    return events

def _is_track_id(chunk_id):
    """True for "MTrk", tolerating one corrupted character (e.g. "MT2k")."""
    return len(chunk_id) == 4 and sum(a != b for a, b in zip(chunk_id, b"MTrk")) <= 1

def _is_alien_id(chunk_id):
    """True for a plausible non-track chunk id (4 ASCII letters/digits)."""
    return len(chunk_id) == 4 and chunk_id.isalnum() and chunk_id.isascii()

def parse_chunk_header(memory_map):
    """Read a chunk header and return its 4-char id and declared byte length."""
    chunk_id = memory_map.read(4).decode('latin-1')
    chunk_length = struct.unpack(">I", memory_map.read(4))[0]
    return chunk_id, chunk_length

@dataclass
class MidiTrack:
    """A parsed MIDI track containing an ordered sequence of events."""

    events: list

    @classmethod
    def from_memory_map(cls, memory_map):
        """Parse the next track chunk, skipping any unknown chunk before it.

        Returns None if the end of file is reached before a track chunk.
        """
        size = memory_map.size()
        while memory_map.tell() + 8 <= size:
            pos = memory_map.tell()
            raw_id = memory_map[pos:pos + 4]
            if not _is_track_id(raw_id) and not _is_alien_id(raw_id):
                # Garbage between chunks (e.g. extra bytes after an
                # end-of-track): resynchronise on the next track chunk
                next_track = memory_map.find(b"MTrk", pos + 1)
                if next_track == -1:
                    return None
                memory_map.seek(next_track)
                continue
            _, chunk_length = parse_chunk_header(memory_map)
            start = memory_map.tell()
            declared_end = start + chunk_length
            if not _is_track_id(raw_id):
                # Alien chunk: allowed by the spec, must be ignored
                memory_map.seek(min(declared_end, size))
                continue
            events = parse_events(memory_map, declared_end)
            # If the declared length points further to a valid chunk header,
            # trust it (skips trailing bytes after the end-of-track marker)
            if memory_map.tell() < declared_end <= size - 4:
                next_id = memory_map[declared_end:declared_end + 4]
                if _is_track_id(next_id) or _is_alien_id(next_id):
                    memory_map.seek(declared_end)
            return cls(events)
        return None

def parse_header(memory_map):
    """Parse the MIDI file header and return format, track count, and PPQN."""
    chunk_id, header_length = parse_chunk_header(memory_map)
    if chunk_id != "MThd" or header_length < 6:
        raise ValueError("missing MThd header")
    header_start = memory_map.tell()
    midi_format = struct.unpack(">H", memory_map.read(2))[0]
    tracks_count = struct.unpack(">H", memory_map.read(2))[0]
    ppqn = struct.unpack(">H", memory_map.read(2))[0]
    if midi_format not in (0, 1, 2):
        raise ValueError(f"unsupported format {midi_format}")
    if ppqn & 0x8000:
        # SMPTE division: high byte = -frames per second, low byte = ticks per frame
        frames_per_second = 256 - (ppqn >> 8)
        ticks_per_frame = ppqn & 0xFF
        if frames_per_second <= 0 or ticks_per_frame == 0:
            raise ValueError("invalid SMPTE time division")
    elif ppqn == 0:
        raise ValueError("time division is 0")
    memory_map.seek(header_start + header_length)
    return midi_format, tracks_count, ppqn

def parse_tracks(memory_map, tracks_count):
    """Parse the declared number of MIDI track chunks (fewer if file is short)."""
    tracks = []
    for _ in range(tracks_count):
        track = MidiTrack.from_memory_map(memory_map)
        if track is None:
            break
        tracks.append(track)
    return tracks

@dataclass
class MIDIFile:
    """Parsed MIDI file metadata and track data."""

    midi_format: int
    ppqn: int
    tempo: int
    tracks: list[MidiTrack]

    @property
    def smpte_seconds_per_tick(self):
        """Fixed tick duration for SMPTE-timed files, None for PPQN files."""
        if not self.ppqn & 0x8000:
            return None
        frames_per_second = 256 - (self.ppqn >> 8)
        if frames_per_second == 29:
            frames_per_second = 29.97  # drop-frame
        return 1 / (frames_per_second * (self.ppqn & 0xFF))

    @classmethod
    def from_file(cls, file_path):
        """Read a MIDI file from disk and parse its header and tracks."""
        with open(file_path, "rb") as f:
            if os.fstat(f.fileno()).st_size < 14:
                raise ValueError("Invalid MIDI file: file too small")
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as memory_map:
                try:
                    midi_format, tracks_count, ppqn = parse_header(memory_map)
                    tracks = parse_tracks(memory_map, tracks_count)
                except (struct.error, ValueError) as e:
                    # struct.error / mmap seek errors come from truncated data
                    raise ValueError(f"Invalid MIDI file: {e}") from e
        tempo = -1 # initialisation
        return cls(midi_format, ppqn, tempo, tracks)

@dataclass
class TempoEventRecord:
    """Tempo change with its corresponding tick and elapsed-time positions."""

    time_in_ticks: int
    time_in_seconds: int
    tempo: int

class TempoMap:
    """Convert MIDI tick positions to elapsed seconds using tempo events."""

    def __init__(self, midi_file):
        self.ppqn = midi_file.ppqn
        self.smpte_seconds_per_tick = midi_file.smpte_seconds_per_tick
        self.midi_format = midi_file.midi_format
        self.compute_tempo_tracks(midi_file)

    def compute_tempo_tracks(self, midi_file):
        """Collect tempo changes and their elapsed times for each track."""
        tracks = midi_file.tracks
        if midi_file.midi_format == 1:
            tracks = tracks[0:1]
        self.tempo_tracks = [[] for _ in tracks] or [[]]
        for track_index, track in enumerate(tracks):
            time_in_ticks = 0
            time_in_seconds = 0
            tempo_events = self.tempo_tracks[track_index]
            for event in track.events:
                time_in_ticks += event.delta_time
                time_in_seconds = self.time_in_ticks_to_seconds(track_index, time_in_ticks)
                if not isinstance(event, TempoEvent):
                    continue
                tempo_events.append(TempoEventRecord(time_in_ticks, time_in_seconds, event.tempo))

    def time_in_ticks_to_seconds(self, track_index, time_in_ticks):
        """Convert a track's tick position to seconds."""
        if self.smpte_seconds_per_tick is not None:
            # SMPTE timing is absolute: tempo events do not apply
            return time_in_ticks * self.smpte_seconds_per_tick
        track_index = track_index if self.midi_format != 1 else 0
        tempo_events = self.tempo_tracks[track_index]
        def match_function(event):
            return event.time_in_ticks <= time_in_ticks
        matched_events = filter(match_function, reversed(tempo_events))
        tempo_event = next(matched_events, TempoEventRecord(0, 0, 500_000))
        microseconds_per_tick = tempo_event.tempo / self.ppqn
        seconds_per_tick = microseconds_per_tick / 1_000_000
        elapsed_seconds = (time_in_ticks - tempo_event.time_in_ticks) * seconds_per_tick
        return tempo_event.time_in_seconds + elapsed_seconds

# Notes:
# - It is possible for multiple consecutive Note On Events to happen on the same
#   channel and note number. The `numberOfNotes` member in NoteOnRecord represents
#   the number of such consecutive events. Note Off Events decrement that number
#   and are only considered when that number becomes 1.
# - The MIDI parser takes care of running-status Note On Events with zero velocity
#   so the code needn't check for that.

@dataclass
class NoteOnRecord:
    """Record an active note-on event and overlapping-note count."""

    ticks: int
    time: float
    velocity: float
    number_of_notes: int = 1

class TrackState:
    """Track timing and active note-on state while parsing events."""

    def __init__(self):
        self.time_in_ticks = 0
        self.time_in_seconds = 0
        self.note_on_table = {}

    def update_time(self, track_index, tempo_map, delta_time):
        """Advance the track clock by an event's delta time."""
        self.time_in_ticks += delta_time
        self.time_in_seconds = tempo_map.time_in_ticks_to_seconds(track_index, self.time_in_ticks)

    def record_note_on(self, event):
        """Record a note-on event, counting repeated active notes."""
        key = (event.channel, event.note)
        if key in self.note_on_table:
            self.note_on_table[key].number_of_notes += 1
        else:
            self.note_on_table[key] = NoteOnRecord(self.time_in_ticks, self.time_in_seconds,
                                                   event.velocity / 127)

    def get_corresponding_note_on_record(self, event):
        """Match a note-off event to its active note-on record."""
        key = (event.channel, event.note)
        note_on_record = self.note_on_table.get(key)
        if note_on_record is None:
            # Note Off without matching Note On: ignore it
            return None
        if note_on_record.number_of_notes == 1:
            del self.note_on_table[key]
            return note_on_record
        else:
            note_on_record.number_of_notes -= 1
            return None

def read_midi_file(path):
    """Parse a MIDI file into tracks containing timed notes."""
    midi_file = MIDIFile.from_file(path)
    tempo_map = TempoMap(midi_file)
    # set tempo to tempo value if fixe for all midi_file
    if len(tempo_map.tempo_tracks) == 1:
        first_tempos = tempo_map.tempo_tracks[0]
        # No tempo event means default tempo: 120 BPM = 500000 µs per quarter note
        tempo = first_tempos[0].tempo if first_tempos else 500_000
    else:
        tempo = 0
    midi_file.tempo = tempo
    working_tracks = []
    file_tracks = midi_file.tracks if midi_file.midi_format != 1 else midi_file.tracks[1:]
    track_index_used = 0
    for track_index, track in enumerate(file_tracks):
        notes = []
        notes_used = []
        track_name = ""
        track_state = TrackState()
        min_note = 1000
        max_note = 0
        min_velo = 127
        max_velo = 0
        min_duration_in_ticks = 1000000
        for event in track.events:
            track_state.update_time(track_index, tempo_map, event.delta_time)
            if isinstance(event, TrackNameEvent):
                track_name = event.name
            elif isinstance(event, NoteOnEvent):
                track_state.record_note_on(event)
                min_note = min(min_note, event.note)
                max_note = max(max_note, event.note)
                min_velo = min(min_velo, event.velocity)
                max_velo = max(max_velo, event.velocity)
                if event.note not in notes_used:
                    notes_used.append(event.note)
            elif isinstance(event, NoteOffEvent):
                note_on_record = track_state.get_corresponding_note_on_record(event)
                if note_on_record is None:
                    continue
                start_time = note_on_record.time
                velocity = note_on_record.velocity
                end_time = track_state.time_in_seconds
                notes.append(MIDINote(event.channel, event.note, start_time, end_time, velocity))
                min_duration_in_ticks = min(min_duration_in_ticks,
                                            track_state.time_in_ticks - note_on_record.ticks)
        if notes:
            working_tracks.append(MIDITrack(track_name, track_index_used, min_note,
                                  max_note, min_velo, max_velo, notes, notes_used))
            track_index_used += 1
    if midi_file.midi_format == 0 and working_tracks:
        track_index_used = 0
        tracks = []
        for channel in range(16):
            notes = []
            notes_used = []
            min_note = 1000
            max_note = 0
            min_velo = 127
            max_velo = 0
            for note in working_tracks[0].notes:
                if note.channel == channel:
                    notes.append(note)
                    min_note = min(min_note, note.note_number)
                    max_note = max(max_note, note.note_number)
                    min_velo = min(min_velo, note.velocity)
                    max_velo = max(max_velo, note.velocity)
                    if note.note_number not in notes_used:
                        notes_used.append(note.note_number)
            if notes:
                tracks.append(MIDITrack(f"{working_tracks[0].name}-ch{channel}", track_index_used,
                                        min_note, max_note, min_velo, max_velo, notes, notes_used))
                track_index_used += 1
    else:
        tracks = working_tracks

    if not tracks:
        raise ValueError("No playable notes found in MIDI file")

    return midi_file, tempo_map, tracks
