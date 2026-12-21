import { useEffect, useState } from "react";

export default function App() {
  const [message, setMessage] = useState("Hello World");

  useEffect(() => {
    fetch(new URL("./api/v1/hello", window.location.href))
      .then((r) => r.json())
      .then((d) => setMessage(d.message))
      .catch(() => undefined);
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: "4rem", textAlign: "center" }}>
      <h1>{message}</h1>
      <p>Planning PE — Bloc 0.1</p>
    </main>
  );
}
