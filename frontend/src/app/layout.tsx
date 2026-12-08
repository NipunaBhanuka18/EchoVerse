import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "EchoVerse-Sim",
  description: "Emergent multi-agent society & economy sandbox",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
