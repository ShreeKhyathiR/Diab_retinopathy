
from winotify import Notification, audio
import time

toast = Notification(
    app_id="Diabetes AI Care",
    title="Test Notification",
    msg="Windows notifications are working!",
    duration="short"
)

toast.set_audio(audio.Default, loop=False)
toast.show()

print("Notification test sent. Check the Windows notification area.")
time.sleep(5)
