import qr from "./inject-qr.png";

export default function QrPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 px-4">
      <h1 className="font-display text-4xl">Scan to hack us</h1>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={qr.src}
        width={320}
        height={320}
        alt="QR code that opens the Handrail inject form"
        className="rounded-lg bg-paper p-3"
      />
      <p className="text-paper/70">Write your own prompt injection and watch both agents react.</p>
    </main>
  );
}