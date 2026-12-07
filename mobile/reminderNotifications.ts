import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import type { Reminder } from "./types";

const PREFIX = "yueling-reminder:";
const CHANNEL = "yueling-reminders";

function managed(notification: Notifications.NotificationRequest) {
  return notification.identifier.startsWith(PREFIX) ||
    ["悦龄提醒", "灵犀提醒"].includes(notification.content.title ?? "");
}

export async function cancelReminderNotifications(ids?: string[]) {
  const scheduled = await Notifications.getAllScheduledNotificationsAsync();
  for (const notification of scheduled.filter(managed)) {
    if (!ids || !notification.identifier.startsWith(PREFIX) ||
      ids.includes(notification.identifier.slice(PREFIX.length))) {
      await Notifications.cancelScheduledNotificationAsync(notification.identifier);
    }
  }
}

export async function syncReminderNotifications(server: string, reminders: Reminder[], requestPermission: boolean) {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync(CHANNEL, {
      name: "悦龄提醒", importance: Notifications.AndroidImportance.HIGH,
    });
  }
  let permission = await Notifications.getPermissionsAsync();
  if (requestPermission && !permission.granted && permission.canAskAgain) {
    permission = await Notifications.requestPermissionsAsync();
  }
  const channel = Platform.OS === "android" ? await Notifications.getNotificationChannelAsync(CHANNEL) : null;
  const enabled = permission.granted && channel?.importance !== Notifications.AndroidImportance.NONE;
  const desired = new Map(reminders.filter((reminder) =>
    reminder.status === "active" && Number.isFinite(Date.parse(reminder.due_at)),
  ).map((reminder) => [PREFIX + reminder.id, reminder]));
  const scheduled = await Notifications.getAllScheduledNotificationsAsync();
  for (const notification of scheduled.filter(managed)) {
    const reminder = desired.get(notification.identifier);
    const data = notification.content.data;
    if (enabled && reminder && data?.server === server && data?.dueAt === reminder.due_at &&
      notification.content.body === reminder.title) {
      desired.delete(notification.identifier);
    } else {
      await Notifications.cancelScheduledNotificationAsync(notification.identifier);
    }
  }
  if (!enabled) return permission.canAskAgain && !permission.granted ? "permission" : "settings";
  for (const [identifier, reminder] of desired) {
    const date = new Date(reminder.due_at);
    if (date.getTime() <= Date.now()) continue;
    await Notifications.scheduleNotificationAsync({
      identifier,
      content: { title: "悦龄提醒", body: reminder.title, sound: true, data: { server, dueAt: reminder.due_at } },
      trigger: { type: Notifications.SchedulableTriggerInputTypes.DATE, date, channelId: CHANNEL },
    });
  }
  return "enabled";
}
