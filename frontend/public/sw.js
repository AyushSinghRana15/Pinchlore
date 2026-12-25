// Shows notifications. They never contain what was said, because a locked screen isn't private.
self.addEventListener("push", (event) => {
  const { title = "Pinchlore", body = "" } = event.data?.json() ?? {};
  event.waitUntil(self.registration.showNotification(title, { body, tag: "message", icon: "/icon.svg" }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil((async () => {
    const [open] = await self.clients.matchAll({ type: "window" });
    return open ? open.focus() : self.clients.openWindow("/");
  })());
});
