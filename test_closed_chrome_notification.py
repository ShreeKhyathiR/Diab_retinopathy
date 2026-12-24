
from winotify import Notification, audio
import time

print("Chrome-closed notification test started.")
print("Close Chrome now. Keep this terminal open.")
print("A notification should appear in 30 seconds.")

time.sleep(30)

toast = Notification(
    app_id="Diabetes AI Care",
    title="Medication Reminder Test",
    msg="This is a test reminder from Diabetes AI Care.",
    duration="long"
)

toast.set_audio(audio.Default, loop=False)
toast.show()

print("Notification request sent.")
