import type { Metadata } from "next";
import "./globals.css";

import { AuthHeader } from "@/components/auth-header";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "RCM Copilot",
  description: "AI-powered assistant for medical billing teams.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-background text-foreground antialiased">
        <Providers>
          <AuthHeader />
          {children}
        </Providers>
      </body>
    </html>
  );
}
