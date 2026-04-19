import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";

/**
 * Routes that require an authenticated user.
 *
 * The home page (`/`) and Clerk's sign-in/sign-up pages stay public.
 * `/denials/*` and every future feature route is gated by listing the
 * pattern here — keeping it explicit (rather than "everything except
 * X") means a freshly added feature route is private by default unless
 * we forget to add it, in which case Next will still render but users
 * won't be signed in.
 */
const isProtectedRoute = createRouteMatcher([
  "/denials(.*)",
]);

export default clerkMiddleware((auth, req) => {
  if (isProtectedRoute(req)) {
    auth().protect();
  }
});

export const config = {
  // Lifted verbatim from the Clerk Next.js quickstart — runs on every
  // request except for Next internals and static asset extensions. The
  // `(api|trpc)(.*)` line keeps middleware active on API routes if we
  // ever add a Next.js API proxy in front of the FastAPI backend.
  matcher: [
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
  ],
};
