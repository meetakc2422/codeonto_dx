import { Alert, Platform } from 'react-native';

/** Popups that work everywhere. React Native's Alert does nothing in a browser (the app's web version), so there the browser's
 *  own dialogs are used. */
const web = Platform.OS === 'web';
const text = (title: string, message?: string) => (message ? `${title}\n\n${message}` : title);

export function notify(title: string, message?: string) {
  if (web) window.alert(text(title, message));
  else Alert.alert(title, message);
}

/** Ask before doing something that can't be undone; `onOk` runs only if the person agrees. */
export function confirm(title: string, message: string, okLabel: string, onOk: () => void) {
  if (web) { if (window.confirm(text(title, message))) onOk(); }
  else Alert.alert(title, message, [{ text: 'Cancel', style: 'cancel' }, { text: okLabel, onPress: onOk }]);
}
