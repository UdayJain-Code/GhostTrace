import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { api, type Overview, type Session, type User } from "../api";
import { LampScene } from "../components/LampScene";
import { Logo, Notice } from "../components/ui";
import { spreadFrom } from "../lamp";

export function Login({ demo: allowed }: { demo: boolean }) {
  const client = useQueryClient();
  const [form, setForm] = useState(false);
  const pressed = useRef<Element | null>(null);
  const enter = async (user: User) => {
    await client.prefetchQuery({ queryKey: ["overview"], queryFn: () => api<Overview>("/overview") });
    spreadFrom(pressed.current, () => client.setQueryData<Session>(["session"], { user, demo: allowed }), 60);
  };
  const demo = useMutation({ mutationFn: (role: string) => api<User>("/auth/demo", "POST", { role }), onSuccess: enter });
  const login = useMutation({ mutationFn: (body: object) => api<User>("/auth/login", "POST", body), onSuccess: enter });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    pressed.current = (e.nativeEvent as SubmitEvent).submitter;
    login.mutate(Object.fromEntries(new FormData(e.currentTarget)));
  };
  const choose = (role: string) => (e: { currentTarget: Element }) => { pressed.current = e.currentTarget; demo.mutate(role); };
  const showForm = form || !allowed;
  const error = demo.error ?? login.error;

  return (
    <main data-theme="uv" className="relative min-h-dvh overflow-hidden bg-canvas text-body">
      <LampScene />
      <div className="pointer-events-none relative flex min-h-dvh flex-col px-5 py-6 sm:px-10 lg:px-16 lg:py-10 [&_button]:pointer-events-auto [&_form]:pointer-events-auto">
        <Logo />
        <div className="max-w-[38rem] pt-14 lg:my-auto lg:py-10">
          <h1 className="text-[clamp(2.7rem,5.6vw,5rem)]! leading-[0.98] font-medium! tracking-[-0.045em]!">One line leaked. Which file did it come from?</h1>
          <p className="mt-6 max-w-[29rem] text-[1.125rem] leading-relaxed text-body">
            GhostTrace hides a mark inside the lines that matter. When one turns up where it shouldn't, the mark leads back to the page.
          </p>
          <div className="mt-8">
            {showForm ? (
              <form onSubmit={submit} className="grid max-w-sm gap-4">
                <label><span className="label">Email</span><input className="field" name="email" type="email" autoComplete="username" required /></label>
                <label><span className="label">Password</span><input className="field" name="password" type="password" autoComplete="current-password" required /></label>
                <button className="btn btn-main" disabled={login.isPending}>Sign in</button>
              </form>
            ) : (
              <div className="flex flex-wrap gap-3">
                <button className="btn btn-main min-h-12! px-6! text-base!" disabled={demo.isPending || demo.isSuccess} onClick={choose("OWNER")}>Enter as document owner</button>
                <button className="btn min-h-12! bg-white/5! px-6! text-base! backdrop-blur-md hover:bg-white/10!" disabled={demo.isPending || demo.isSuccess} onClick={choose("ANALYST")}>Enter as security analyst</button>
              </div>
            )}
            {allowed && (
              <button className="mt-5 text-sm text-mute hover:text-ink" onClick={() => setForm(!form)}>
                {form ? "Use a demo account" : "Sign in with email and password"}
              </button>
            )}
            {error && <div className="mt-4 max-w-sm"><Notice>{error.message}</Notice></div>}
          </div>
        </div>
        {allowed && <p className="mt-auto hidden pt-8 text-sm text-mute lg:block">Demo workspace. Every document in it is invented.</p>}
      </div>
    </main>
  );
}
