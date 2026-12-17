import { useEffect, useState } from "react";
import { Home } from "./Home";
import { RoomPage } from "./Room";

// Two routes don't justify a router library.
export function App() {
  const [path, setPath] = useState(window.location.pathname);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = (to: string) => {
    window.history.pushState(null, "", to);
    setPath(to);
    window.scrollTo(0, 0);
  };

  const match = path.match(/^\/r\/([A-Za-z0-9]{6})\/?$/);
  return (
    <div className="app">
      <header className="topbar">
        <a
          href="/"
          className="brand"
          onClick={(e) => {
            e.preventDefault();
            navigate("/");
          }}
        >
          🍜 Nomsensus
        </a>
      </header>
      <main>
        {match ? (
          <RoomPage key={match[1]} code={match[1].toUpperCase()} navigate={navigate} />
        ) : (
          <Home navigate={navigate} />
        )}
      </main>
    </div>
  );
}
