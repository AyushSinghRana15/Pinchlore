import { api, problem } from "./api";

export const canNotify = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

export async function notifying(): Promise<boolean> {
  if (!canNotify()) return false;
  const worker = await navigator.serviceWorker.getRegistration();
  return Boolean(await worker?.pushManager.getSubscription()) && Notification.permission === "granted";
}

export async function turnOn(key: string): Promise<void> {
  if ((await Notification.requestPermission()) !== "granted") throw new Error("Notifications are blocked for this site. You can allow them in your browser's settings.");
  await navigator.serviceWorker.register("/sw.js");
  const worker = await navigator.serviceWorker.ready;
  const subscription = await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  const { endpoint, keys } = subscription.toJSON();
  const { error } = await api.POST("/api/notifications", { body: { endpoint: endpoint!, p256dh: keys!.p256dh, auth: keys!.auth } });
  if (error) { await subscription.unsubscribe(); throw new Error(problem(error)); }
}

export async function turnOff(): Promise<void> {
  const subscription = await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription();
  if (!subscription) return;
  await api.POST("/api/notifications/off", { body: { endpoint: subscription.endpoint } });
  await subscription.unsubscribe();
}
