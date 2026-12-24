
from winotify import Notification, audio

notification = Notification(
    app_id="Diabetes AI Care",
    title="Diabetes AI Care — Test",
    msg="Windows desktop notifications are working!",
    duration="long"
)

notification.set_audio(audio.Default, loop=False)
notification.show()

print("Windows notification test sent.")
