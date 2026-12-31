import { useState, useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Search,
  Files,
  Layers,
  Database,
  ChevronRight,
  FileText,
  ScanLine,
  Sheet,
  ArrowDownToLine,
  Copy,
  ShieldCheck,
  X,
  Folder,
  ArrowUpRight,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import './styles.css';

type Hit = {
  id: number;
  loc_type: string;
  loc_label: string;
  rel_path: string;
  snippet: string;
  sha256: string;
};
type Preview = { text: string; boxes: number[][]; grid: { name: string; value: string }[][] };
type Library = { count: number; duplicates: string[][] };
const samples = ['INV-2026-041', 'AX-850-B', '71020', '空调保养', 'penyelenggaraan', 'PAYROLLORCHID'];
const icon = (h: Hit) =>
  h.loc_type === 'excel_cell' ? Sheet : h.loc_type.includes('ocr') ? ScanLine : FileText;
function Mark({ text, q }: { text: string; q: string }) {
  const i = text.toLowerCase().indexOf(q.toLowerCase());
  if (i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <mark>{text.slice(i, i + q.length)}</mark>
      {text.slice(i + q.length)}
    </>
  );
}
function Viewer({ hit, user, q }: { hit: Hit; user: string; q: string }) {
  const [view, setView] = useState<Preview>();
  const [error, setError] = useState(false);
  const [zoom, setZoom] = useState(false);
  const url = '/api/preview/' + hit.id + '?' + new URLSearchParams({ q, user });
  useEffect(() => {
    let active = true;
    fetch(url)
      .then(async (r) => {
        if (!r.ok) throw Error();
        const data = await r.json();
        if (active) setView(data);
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
    };
  }, [url]);
  const picture = hit.loc_type.startsWith('pdf') || hit.loc_type.includes('ocr');
  const Icon = icon(hit);
  return (
    <section className="viewer" id="preview">
      <div className="bar">
        <Icon />
        <div>
          <strong>{hit.rel_path.split('/').at(-1)}</strong>
          <small>{hit.rel_path.split('/').slice(0, -1).join(' / ')}</small>
        </div>
        <span>{hit.loc_label}</span>
        {picture && (
          <button aria-label="Toggle zoom" onClick={() => setZoom(!zoom)}>
            {zoom ? <ZoomOut /> : <ZoomIn />}
          </button>
        )}
      </div>
      {error ? (
        <p>Preview unavailable. Run your search again.</p>
      ) : !view ? (
        <p>Reading document…</p>
      ) : (
        <>
          <div className="stage">
            {picture ? (
              <div className={zoom ? 'paper zoom' : 'paper'}>
                <img src={url + '&image=1'} alt={'Preview of ' + hit.loc_label} />
                {view.boxes.map(([x, y, w, h], i) => (
                  <div
                    key={i}
                    className={'box ' + (hit.loc_type.includes('ocr') ? 'ocr' : '')}
                    style={{
                      left: x * 100 + '%',
                      top: y * 100 + '%',
                      width: w * 100 + '%',
                      height: h * 100 + '%',
                    }}
                  />
                ))}
              </div>
            ) : view.grid.length ? (
              <div className="gridwrap">
                <table>
                  <tbody>
                    {view.grid.map((r, i) => (
                      <tr key={i}>
                        {r.map((c) => (
                          <td key={c.name} className={hit.loc_label.endsWith('!' + c.name) ? 'target' : ''}>
                            <small>{c.name}</small>
                            {c.value}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="excerpt">
                <small>{hit.loc_label}</small>
                <Mark text={view.text} q={q} />
              </div>
            )}
          </div>
          <div className="meta">
            <strong>{hit.loc_type.includes('ocr') ? 'OCR transcript' : 'Source text'}</strong>
            <p>
              <Mark text={view.text} q={q} />
            </p>
            <code>SHA-256 · {hit.sha256.slice(0, 24)}…</code>
          </div>
        </>
      )}
    </section>
  );
}
function Workspace({ user }: { user: string }) {
  const [input, setInput] = useState('INV-2026-041');
  const [q, setQ] = useState(input);
  const [rev, setRev] = useState(0);
  const [result, setResult] = useState<{ total: number; hits: Hit[] }>();
  const [library, setLibrary] = useState<Library>();
  const [selected, setSelected] = useState(0);
  const [error, setError] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const params = new URLSearchParams({ q, user });
  const run = (s: string) => {
    setInput(s);
    setQ(s.trim());
    setSelected(0);
    setResult(undefined);
    setRev((n) => n + 1);
  };
  useEffect(() => {
    let live = true;
    setError(false);
    Promise.all(
      ['/api/search?' + params, '/api/library?user=' + user].map(async (path) => {
        const r = await fetch(path);
        if (!r.ok) throw Error();
        return r.json();
      }),
    )
      .then(([res, lib]) => {
        if (live) {
          setLibrary(lib);
          setResult(res);
        }
      })
      .catch(() => {
        if (live) setError(true);
      });
    return () => {
      live = false;
    };
  }, [q, user, rev]);
  const hit = result?.hits[selected];
  return (
    <main>
      <div className="title">
        <div>
          <h1>Search workspace</h1>
          <p>
            <Folder /> SME shared drive <ChevronRight />
            {library?.count ?? '…'} visible files
          </p>
        </div>
        <button className="dup" onClick={() => dialog.current?.showModal()}>
          <Copy />
          {library?.duplicates.length ?? 0} duplicate groups
        </button>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(input);
        }}
      >
        <Search />
        <input
          type="search"
          aria-label="Search documents"
          placeholder="Search text, file names or reference numbers"
          maxLength={120}
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button disabled={!input.trim()}>
          Search <ArrowUpRight />
        </button>
      </form>
      <div className="samples">
        <span>Try</span>
        {samples.map((s) => (
          <button key={s} aria-pressed={q === s} onClick={() => run(s)}>
            {s}
          </button>
        ))}
      </div>
      {error ? (
        <p role="alert">Search unavailable. Check the local index.</p>
      ) : result ? (
        <div className="board">
          <section className="results">
            <div className="bar">
              <Layers />
              <strong>
                {result.total} {result.total === 1 ? 'match' : 'matches'}
              </strong>
              {result.total > 0 && (
                <a href={'/api/export?' + params}>
                  <ArrowDownToLine /> CSV
                </a>
              )}
            </div>
            {!result.total && (
              <div className="empty">
                <Search />
                No matches in this workspace.
              </div>
            )}
            {result.hits.map((h, i) => {
              const Icon = icon(h);
              return (
                <button
                  key={h.id}
                  className="hit"
                  aria-current={i === selected}
                  onClick={() => {
                    setSelected(i);
                    if (innerWidth < 820) document.getElementById('preview')?.scrollIntoView();
                  }}
                >
                  <div>
                    <Icon />
                    <strong>{h.rel_path.split('/').at(-1)}</strong>
                  </div>
                  <small>
                    {h.loc_label} · {h.loc_type.includes('ocr') ? 'OCR' : h.rel_path.split('/')[0]}
                  </small>
                  <p>
                    <Mark text={h.snippet} q={q} />
                  </p>
                </button>
              );
            })}
            {result.total > 50 && <p>First 50 results. Export CSV for all matches.</p>}
          </section>
          {hit ? (
            <Viewer key={hit.id + q} hit={hit} q={q} user={user} />
          ) : (
            <div className="empty">
              <Files />
              Try a different search term.
            </div>
          )}
        </div>
      ) : (
        <p>Searching…</p>
      )}
      <dialog ref={dialog}>
        <div className="bar">
          <Copy />
          <strong>Identical files</strong>
          <button aria-label="Close" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </div>
        {library?.duplicates.map((g) => (
          <section key={g[0]}>
            {g.map((p) => (
              <p key={p}>{p}</p>
            ))}
          </section>
        ))}
        {!library?.duplicates.length && <p>No duplicates in this view.</p>}
      </dialog>
    </main>
  );
}
function App() {
  const [role, setRole] = useState('staff');
  return (
    <>
      <header>
        <nav>
          <div className="brand">
            <i>
              <Files />
            </i>
            DocFind
          </div>
          <span className="local">
            <Database />
            Local index
          </span>
          <label>
            <ShieldCheck />
            Demo role
            <select aria-label="Demo role" value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="staff">Staff</option>
              <option value="finance">Finance</option>
              <option value="admin">Admin</option>
            </select>
          </label>
        </nav>
      </header>
      <Workspace key={role} user={role} />
    </>
  );
}
createRoot(document.getElementById('root')!).render(<App />);
