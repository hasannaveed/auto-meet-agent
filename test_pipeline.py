from config import Config
from meet_joiner import MeetJoiner
from meeting_pipeline import MeetingPipeline
import time

config = Config()
joiner = MeetJoiner(config)
pipeline = MeetingPipeline(config)

link = input("Paste your Meet link: ")

print("Joining...")
success = joiner.join_meeting(link)

if success:
    print("🎙️ Starting recording...")
    pipeline.start_recording("Test_Meeting")
    
    print("\n✅ In meeting and recording!")
    print("Let it run for a bit, then press Enter to stop.\n")
    input("Press Enter to stop recording and generate notes...")
    
    print("Stopping recording and processing...")
    pipeline.stop_and_process("Test Meeting")
    
    # Wait for background processing to finish
    print("⏳ Transcribing and generating notes (this may take a few minutes)...")
    while pipeline._processing:
        time.sleep(2)
    
    print("\n✅ Done! Check the folders:")
    print("  recordings/  — WAV audio file")
    print("  transcripts/ — Raw transcript")
    print("  notes/       — AI lecture notes")
    
    input("\nPress Enter to leave meeting...")
    joiner.leave_meeting()
else:
    print("❌ Failed to join")

joiner.cleanup()