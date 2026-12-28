import "./globals.css";
import { AuthProvider } from "../contexts/auth-context";
import { WorkspaceProvider } from "../contexts/workspace-context";

export const metadata = {
  title: {
    default: "SignalIntel — AI-Powered Business Intelligence",
    template: "%s | SignalIntel",
  },
  description:
    "Discover competitors, monitor market signals, and uncover business opportunities with SignalIntel, an AI-powered business intelligence platform.",
  applicationName: "SignalIntel",
  manifest: "/manifest.json",
  icons: {
    icon: [{ url: "/favicon.svg", type: "image/svg+xml" }],
    shortcut: ["/favicon.svg"],
  },
  openGraph: {
    title: "SignalIntel — AI-Powered Business Intelligence",
    description:
      "Turn Market Signals Into Business Intelligence. Discover competitors, understand market movements, and uncover growth opportunities.",
    siteName: "SignalIntel",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "SignalIntel — AI-Powered Business Intelligence",
    description:
      "Turn Market Signals Into Business Intelligence. AI-powered competitor discovery and market research.",
  },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900">
        <AuthProvider>
          <WorkspaceProvider>{children}</WorkspaceProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
