import xml.etree.ElementTree as ET
import re
from mido import Message, MidiFile, MidiTrack, bpm2tempo, MetaMessage

# ========================================================
# SETTINGS: CHANGE THESE FOR EACH EXPORT
# ========================================================
INPUT_FILE = 'qualquer coisa 1 Edit 1.tracktionedit'    # ---> PUT YOUR FILE PATH HERE
OUTPUT_FILE = 'reaper_export_aligned.mid'
# ========================================================

def waveform_to_midi_multitrack_aligned():
    # read and scrub the XML (Bulletproof regex fix)
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8') as file:
            xml_content = file.read()
    except FileNotFoundError:
        print(f"❌ Error: Could not find the file '{INPUT_FILE}'.")
        return

    xml_content = re.sub(r'([a-zA-Z0-9_]+):([a-zA-Z0-9_]+)=', r'\1_\2=', xml_content)
    root = ET.fromstring(xml_content)

    mid = MidiFile(ticks_per_beat=480, type=1)
    
    # create Global Tempo Track
    tempo_track = MidiTrack()
    mid.tracks.append(tempo_track)
    
    tempo_bpm = 120.0
    tempo_seq = root.find('.//TEMPOSEQUENCE/TEMPO')
    if tempo_seq is not None:
        tempo_bpm = float(tempo_seq.get('bpm', 120.0))
    tempo_track.append(MetaMessage('set_tempo', tempo=bpm2tempo(tempo_bpm), time=0))

    # we need this to convert Waveform's clip positions (seconds) into MIDI ticks (beats)
    beats_per_second = tempo_bpm / 60.0

    # process each Waveform Track separately
    for track_xml in root.findall('.//TRACK'):
        clips = track_xml.findall('.//MIDICLIP')
        
        #   if the track has no MIDI clips, skip it
        if not clips:
            continue 

        # create a new, dedicated MIDI track for this instrument
        midi_track = MidiTrack()
        mid.tracks.append(midi_track)
        
        # extract the track name so the other DAW automatically names the lane
        track_name = track_xml.get('name', 'Instrument')
        midi_track.append(MetaMessage('track_name', name=track_name, time=0))

        events = []
        
        # collect and align all notes for THIS specific track
        for clip in clips:
            # Clip math: Extract timeline placement in seconds
            clip_start_sec = float(clip.get('start', 0.0))
            clip_length_sec = float(clip.get('length', 0.0))
            clip_offset_sec = float(clip.get('offset', 0.0))

            # clip math: Convert to beats
            clip_start_beats = clip_start_sec * beats_per_second
            clip_end_beats = clip_start_beats + (clip_length_sec * beats_per_second)
            clip_offset_beats = clip_offset_sec * beats_per_second

            sequence = clip.find('SEQUENCE')
            if sequence is not None:
                # Waveform channels are 1-16, standard MIDI uses 0-15
                channel = int(sequence.get('channelNumber', 1)) - 1
                channel = max(0, min(15, channel)) 
                
                for note in sequence.findall('NOTE'):
                    pitch = int(note.get('p'))
                    note_b = float(note.get('b'))
                    note_l = float(note.get('l'))
                    velocity = int(note.get('v'))

                    # calculate the true GLOBAL position of the note
                    global_start_beat = clip_start_beats + (note_b - clip_offset_beats)
                    global_end_beat = global_start_beat + note_l

                    # trim filter: Ignore notes hidden outside the clip boundaries
                    if global_start_beat < (clip_start_beats - 0.01) or global_start_beat >= clip_end_beats:
                        continue 
                    
                    # cap note length if it bleeds past the trimmed clip
                    if global_end_beat > clip_end_beats:
                        global_end_beat = clip_end_beats

                    # cnvert to MIDI ticks
                    start_tick = int(global_start_beat * mid.ticks_per_beat)
                    end_tick = int(global_end_beat * mid.ticks_per_beat)

                    events.append({'type': 'note_on', 'time': start_tick, 'note': pitch, 'velocity': velocity, 'channel': channel})
                    events.append({'type': 'note_off', 'time': end_tick, 'note': pitch, 'velocity': 0, 'channel': channel})

        # sort chronological events for THIS specific track
        events.sort(key=lambda x: x['time'])
        
        # convert absolute ticks to relative delta times
        current_tick = 0
        for event in events:
            delta_tick = event['time'] - current_tick
            if event['type'] == 'note_on':
                midi_track.append(Message('note_on', channel=event['channel'], note=event['note'], velocity=event['velocity'], time=delta_tick))
            elif event['type'] == 'note_off':
                midi_track.append(Message('note_off', channel=event['channel'], note=event['note'], velocity=event['velocity'], time=delta_tick))
            current_tick = event['time']

    # save the final file
    mid.save(OUTPUT_FILE)
    print(f"✅ Success! Extracted all tracks with perfect alignment. Saved to '{OUTPUT_FILE}'")

# execute the script
waveform_to_midi_multitrack_aligned()
