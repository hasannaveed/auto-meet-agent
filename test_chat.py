from config import Config
from meet_joiner import MeetJoiner
import time

config = Config()
joiner = MeetJoiner(config)
message = config._data.get("telegram_fixed_chat_message", "Hello")

link = input("Paste your Meet link: ")

print("Joining...")
joiner.join_meeting(link)

time.sleep(10)


print(f"Sending: {message}")
joiner.send_chat_message(message)

input("Press Enter to leave...")
joiner.leave_meeting()
joiner.cleanup()