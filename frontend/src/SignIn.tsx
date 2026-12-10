import { useEffect, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Sprout } from "lucide-react";
import App from "./App";
import { authConfig, saveAccount, signIn, storedAccount, type Account } from "./api";
import { useLang } from "./i18n";
import { Button } from "./ui";

/** Sign-in form. The server answers the same way for a wrong name, a wrong password or a lock. */
export function SignIn({ onSignedIn }: { onSignedIn: (a: Account) => void }) {
  const { L } = useLang();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const account = await signIn(username.trim(), password);
      if (account) onSignedIn(account);
      else
        setError(
          L(
            "ユーザー名またはパスワードが違うか、試行回数が多すぎます。",
            "Wrong username or password, or too many attempts.",
          ),
        );
    } catch {
      setError(L("サービスに接続できません。", "The service is not reachable."));
    } finally {
      setBusy(false);
      setPassword("");
    }
  }
  return (
    <main className="sign-in">
      <form className="card" onSubmit={submit}>
        <div className="brand">
          <span>
            <Sprout size={24} />
          </span>
          Green Carbon
        </div>
        <h1>{L("サインイン", "Sign in")}</h1>
        <label>
          {L("ユーザー名", "Username")}
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            required
          />
        </label>
        <label>
          {L("パスワード", "Password")}
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            required
          />
        </label>
        {error && (
          <p className="sign-in-error" role="alert">
            {error}
          </p>
        )}
        <Button type="submit" disabled={busy}>
          {L("サインイン", "Sign in")}
        </Button>
      </form>
    </main>
  );
}

/** Signed in → the app as that account. Demo mode → the app with the role switcher. Else sign in. */
export default function Root() {
  const config = useQuery({ queryKey: ["auth-config"], queryFn: authConfig });
  const [account, setAccount] = useState(storedAccount);
  useEffect(() => {
    const out = () => setAccount(null);
    window.addEventListener("signed-out", out);
    return () => window.removeEventListener("signed-out", out);
  }, []);
  if (account)
    return (
      <App
        key={account.actor}
        account={account}
        onSignOut={() => {
          saveAccount(null);
          setAccount(null);
        }}
      />
    );
  if (config.isPending) return null;
  if (config.data?.demo) return <App />;
  return <SignIn onSignedIn={setAccount} />;
}
