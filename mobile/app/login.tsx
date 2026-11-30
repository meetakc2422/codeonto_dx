import React, { useRef, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Eye, EyeOff, LockKeyhole, User } from 'lucide-react-native';
import { useAuth } from '../context/AuthContext';
import { Reveal } from '../components/motion';
import { Light, noOutline } from '../constants/Colors';
import { errorText } from '../services/api';

const C = Light;

export default function Login() {
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [focus, setFocus] = useState<'' | 'u' | 'p'>('');
  const passRef = useRef<any>(null);

  const submit = async () => {
    if (!username.trim() || !password) return setError('Enter your username and password');
    setBusy(true);
    setError('');
    try {
      await login(username, password);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={s.page} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <View style={s.box}>
          <Reveal i={0}>
            <View style={s.mark}><Text style={s.markT}>S</Text></View>
            <Text style={s.logo}>Welcome back</Text>
            <Text style={s.sub}>Sign in to see every outlet, every platform, in one place.</Text>
          </Reveal>

          <Reveal i={2}>
            <View style={{ gap: 10, marginTop: 26 }}>
              <View style={[s.field, focus === 'u' && s.fieldOn]}>
                <User size={18} color={C.muted} />
                <TextInput style={s.input} placeholder="Username" placeholderTextColor={C.muted} autoCapitalize="none" autoCorrect={false} textContentType="username" returnKeyType="next"
                  value={username} onChangeText={(v) => { setUsername(v); setError(''); }} onFocus={() => setFocus('u')} onBlur={() => setFocus('')} onSubmitEditing={() => passRef.current?.focus()} />
              </View>
              <View style={[s.field, focus === 'p' && s.fieldOn]}>
                <LockKeyhole size={18} color={C.muted} />
                <TextInput ref={passRef} style={s.input} placeholder="Password" placeholderTextColor={C.muted} secureTextEntry={!show} textContentType="password" returnKeyType="go"
                  value={password} onChangeText={(v) => { setPassword(v); setError(''); }} onFocus={() => setFocus('p')} onBlur={() => setFocus('')} onSubmitEditing={submit} />
                <Pressable onPress={() => setShow(!show)} hitSlop={10} accessibilityLabel={show ? 'Hide password' : 'Show password'}>
                  {show ? <EyeOff size={18} color={C.muted} /> : <Eye size={18} color={C.muted} />}
                </Pressable>
              </View>
              {error ? <Text style={s.error}>{error}</Text> : null}
              <Pressable style={[s.button, busy && { opacity: 0.7 }]} onPress={submit} disabled={busy}>
                {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.buttonText}>Sign in</Text>}
              </Pressable>
            </View>
          </Reveal>

          <Reveal i={4}><Text style={s.foot}>Use the same login as the SocialSpork dashboard.</Text></Reveal>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: C.page },
  scroll: { flexGrow: 1, justifyContent: 'center', padding: 24 },
  box: { width: '100%', maxWidth: 420, alignSelf: 'center' },
  mark: { width: 52, height: 52, borderRadius: 16, backgroundColor: C.accent, alignItems: 'center', justifyContent: 'center', marginBottom: 20 },
  markT: { color: '#fff', fontSize: 26, fontWeight: '800' },
  logo: { color: C.ink, fontSize: 32, fontWeight: '800', letterSpacing: -0.5 },
  sub: { color: C.muted, fontSize: 15, lineHeight: 22, marginTop: 6 },
  field: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: C.tile, borderRadius: 16, paddingHorizontal: 16, borderWidth: 1.5, borderColor: C.line },
  fieldOn: { borderColor: C.accent },
  input: { ...noOutline, flex: 1, color: C.ink, fontSize: 16, paddingVertical: 15 },
  error: { color: C.bad, fontSize: 13, fontWeight: '600' },
  button: { backgroundColor: C.accent, borderRadius: 999, paddingVertical: 16, alignItems: 'center', marginTop: 6 },
  buttonText: { color: '#fff', fontWeight: '800', fontSize: 16 },
  foot: { color: C.muted, fontSize: 12, textAlign: 'center', marginTop: 22 },
});
