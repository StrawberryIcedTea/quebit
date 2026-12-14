import type { Metadata } from "next";
import { Geist_Mono, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import { CompilerProvider } from "@/components/compiler-provider";
import { AppShell } from "@/components/layout/app-shell";
import { ThemeProvider } from "@/components/layout/theme-provider";

// A rounded, contemporary sans for the interface; Geist Mono for code and ids.
const jakarta = Plus_Jakarta_Sans({
  variable: "--font-jakarta",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "QueBit", template: "%s · QueBit" },
  description: "A quantum circuit compiler built from the ground up: see each pass, step through the routing, and measure every model.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${jakarta.variable} ${geistMono.variable} h-full antialiased`} suppressHydrationWarning>
      <body className="flex min-h-full flex-col">
        <ThemeProvider>
          <CompilerProvider>
            <AppShell>{children}</AppShell>
          </CompilerProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
