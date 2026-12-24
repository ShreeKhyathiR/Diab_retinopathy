
self.addEventListener("push", function (event) {
    let data = {};

    if (event.data) {
        try {
            data = event.data.json();
        } catch (error) {
            data = {
                title: "Diabetes AI Care Reminder",
                body: event.data.text()
            };
        }
    }

    const title = data.title || "Diabetes AI Care Reminder";

    const options = {
        body: data.body || "You have a scheduled reminder.",
        icon: "/favicon.ico",
        badge: "/favicon.ico",
        tag: data.tag || "diabetes-care-reminder",
        data: {
            url: data.url || "/monitoring"
        }
    };

    event.waitUntil(
        self.registration.showNotification(title, options)
    );
});

self.addEventListener("notificationclick", function (event) {
    event.notification.close();

    const targetUrl = new URL(
        event.notification.data?.url || "/monitoring",
        self.location.origin
    ).href;

    event.waitUntil(
        clients.matchAll({
            type: "window",
            includeUncontrolled: true
        }).then(function (windowClients) {
            for (const client of windowClients) {
                if (client.url.startsWith(self.location.origin)) {
                    return client.focus().then(function () {
                        return client.navigate(targetUrl);
                    });
                }
            }

            return clients.openWindow(targetUrl);
        })
    );
});
