import "./globals.css";

export const metadata = {
  title: "ServiceLoop Dashboard",
  description: "Review-to-ticket dashboard for restaurants",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

