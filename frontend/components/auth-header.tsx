import Link from "next/link";
import {
  SignedIn,
  SignedOut,
  SignInButton,
  SignUpButton,
  UserButton,
} from "@clerk/nextjs";

/**
 * Top-of-page auth strip rendered globally by the root layout.
 *
 * Signed-out users see sign-in/sign-up CTAs; signed-in users see the
 * Clerk <UserButton/> with their avatar and account menu. The brand
 * link doubles as a link home from any feature page.
 */
export function AuthHeader() {
  return (
    <header className="flex items-center justify-between border-b bg-background px-4 py-3 md:px-6">
      <Link
        href="/"
        className="text-sm font-semibold tracking-tight hover:underline"
      >
        RCM Copilot
      </Link>
      <div className="flex items-center gap-2">
        <SignedOut>
          <SignInButton mode="modal">
            <button className="rounded-md border px-3 py-1.5 text-sm font-medium hover:bg-muted">
              Sign in
            </button>
          </SignInButton>
          <SignUpButton mode="modal">
            <button className="rounded-md bg-foreground px-3 py-1.5 text-sm font-medium text-background hover:opacity-90">
              Sign up
            </button>
          </SignUpButton>
        </SignedOut>
        <SignedIn>
          <UserButton afterSignOutUrl="/" />
        </SignedIn>
      </div>
    </header>
  );
}
