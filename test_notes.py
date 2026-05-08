from config import Config
from ai_summarizer import AISummarizer

config = Config()
summarizer = AISummarizer(config)

# Read your saved transcript
transcript_path = input("Paste path to transcript file: ")
with open(transcript_path, "r", encoding="utf-8") as f:
    transcript = f.read()

print(f"Transcript: {len(transcript)} chars")
print("Generating notes...")

result = summarizer.generate_notes(transcript, course_name="Test Meeting")

print("\n" + "=" * 60)
print("SUMMARY:")
print(result["summary"])
print("\n" + "=" * 60)
print("NOTES:")
print(result["notes"][:500] + "...")
print(f"\nFull notes saved to: {result['notes_path']}")