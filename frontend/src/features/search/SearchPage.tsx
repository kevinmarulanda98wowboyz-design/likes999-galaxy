import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, avatarFor, postMediaFor, relative, type Space, type Tournament, type User } from "../../lib/api";
import { TOURNAMENTS_ENABLED } from "../../lib/features";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import { FollowButton } from "../../components/social/FollowButton";
import { GriidAppShell, GriidAvatar, GriidSkeleton } from "../../design-system";
import { useBack } from "../../lib/useBack";
import styles from "./SearchPage.module.css";

const HISTORY_KEY = "griid.search.history";

function compact(value: number | undefined): string {
  return new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value || 0);
}

function readHistory(): string[] {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(HISTORY_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string").slice(0, 6) : [];
  } catch {
    return [];
  }
}

function resultError(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message || "No se pudo completar la búsqueda.";
}

function Section({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  if (!count) return null;
  return (
    <section className={styles.section}>
      <h2 className={styles.sectionTitle}>
        {title}
        <span>{count}</span>
      </h2>
      <div className={styles.list}>{children}</div>
    </section>
  );
}

function UserRow({ person }: { person: User }) {
  return (
    <div className={styles.row}>
      <Link to={`/u/${person.id}`} className={styles.userLink}>
        <GriidAvatar src={avatarFor(person)} alt="" size={44} ring={person.is_verified ? "gold" : "muted"} online={person.is_online} frame={person.frame} />
        <span className={styles.rowCopy}>
          <strong>
            {person.display_name}
            {person.is_verified ? <Icon name="verified" size={15} filled className={styles.verified} /> : null}
          </strong>
          <small>{person.handle ? `@${person.handle}` : `Jugador #${person.id}`} · {compact(person.followers_count)} seguidores</small>
        </span>
      </Link>
      <FollowButton userId={person.id} displayName={person.display_name} size="sm" />
    </div>
  );
}

function SpaceRow({ space }: { space: Space }) {
  const href = `/${space.kind === "clan" ? "clanes" : "grupos"}/${space.id}`;
  return (
    <Link to={href} className={styles.row}>
      <span className={styles.rowIcon}><Icon name={space.kind === "clan" ? "shield" : "groups"} size={22} /></span>
      <span className={styles.rowCopy}>
        <strong>{space.name}</strong>
        <small>{space.kind_label} · {compact(space.member_count)} miembros{space.region ? ` · ${space.region}` : ""}</small>
      </span>
      <Icon name="chevron_right" size={18} className={styles.chevron} />
    </Link>
  );
}

function TournamentRow({ tournament }: { tournament: Tournament }) {
  return (
    <Link to={`/torneos/${tournament.slug}`} className={styles.row}>
      <span className={styles.rowIcon}><Icon name="emoji_events" size={22} /></span>
      <span className={styles.rowCopy}>
        <strong>{tournament.name}</strong>
        <small>{tournament.mode} · {tournament.participants}/{tournament.max_participants} cupos · {tournament.status}</small>
      </span>
      <Icon name="chevron_right" size={18} className={styles.chevron} />
    </Link>
  );
}

export function SearchPage() {
  const navigate = useNavigate();
  const back = useBack("/explorar");
  const [params, setParams] = useSearchParams();
  const [term, setTerm] = useState(() => params.get("q") || "");
  const [debounced, setDebounced] = useState(term.trim());
  const [history, setHistory] = useState<string[]>(readHistory);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(term.trim()), 240);
    return () => window.clearTimeout(timer);
  }, [term]);

  useEffect(() => {
    const next = new URLSearchParams(window.location.search);
    if (debounced) next.set("q", debounced);
    else next.delete("q");
    if (next.toString() !== window.location.search.replace(/^\?/, "")) {
      setParams(next, { replace: true });
    }
  }, [debounced, setParams]);

  const enabled = debounced.length >= 2;
  const search = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => api.search(debounced),
    enabled,
    staleTime: 20_000,
    retry: 1,
    placeholderData: keepPreviousData
  });
  const spaces = useQuery({
    queryKey: ["search-spaces", debounced],
    queryFn: () => api.spaces({ q: debounced }),
    enabled,
    staleTime: 20_000,
    retry: 1,
    placeholderData: keepPreviousData
  });
  const tournaments = useQuery({
    queryKey: ["search-tournaments"],
    queryFn: api.tournaments,
    enabled: enabled && TOURNAMENTS_ENABLED,
    staleTime: 60_000,
    retry: 1
  });

  const users = search.data?.users ?? [];
  const posts = search.data?.posts ?? [];
  const rewards = search.data?.rewards ?? [];
  const spaceHits = spaces.data?.items ?? [];
  const tournamentHits = useMemo(() => {
    if (!enabled || !TOURNAMENTS_ENABLED) return [];
    const needle = debounced.toLocaleLowerCase("es");
    return (tournaments.data?.items ?? [])
      .filter((item) => [item.name, item.description, item.mode, item.slug].some((value) => value?.toLocaleLowerCase("es").includes(needle)))
      .slice(0, 6);
  }, [debounced, enabled, tournaments.data]);

  const total = users.length + posts.length + spaceHits.length + tournamentHits.length + rewards.length;
  const fetching = search.isFetching || spaces.isFetching || tournaments.isFetching;
  const error = search.error || spaces.error || tournaments.error;

  const remember = (value: string) => {
    const clean = value.trim();
    if (clean.length < 2) return;
    setHistory((current) => {
      const next = [clean, ...current.filter((item) => item !== clean)].slice(0, 6);
      try { window.localStorage.setItem(HISTORY_KEY, JSON.stringify(next)); } catch { /* storage may be blocked */ }
      return next;
    });
  };

  const run = (value: string) => {
    setTerm(value);
    remember(value);
    inputRef.current?.focus();
  };

  return (
    <GriidAppShell showHeader={false}>
      <div className={styles.page} data-testid="search-page">
        <div className={styles.topbar}>
          <button type="button" className={styles.back} onClick={back} aria-label="Volver">
            <Icon name="arrow_back" size={21} />
          </button>
          <form
            className={styles.searchForm}
            role="search"
            onSubmit={(event) => {
              event.preventDefault();
              remember(term);
              inputRef.current?.blur();
            }}
          >
            <Icon name="search" size={19} className={styles.searchIcon} />
            <input
              ref={inputRef}
              value={term}
              onChange={(event) => setTerm(event.target.value)}
              placeholder="Buscar en GRIID"
              aria-label="Buscar en GRIID"
              autoComplete="off"
              enterKeyHint="search"
              spellCheck={false}
            />
            {term ? (
              <button type="button" className={styles.clear} onClick={() => { setTerm(""); inputRef.current?.focus(); }} aria-label="Limpiar búsqueda">
                <Icon name="close" size={17} />
              </button>
            ) : null}
          </form>
          <button type="button" className={styles.cancel} onClick={back}>Cancelar</button>
        </div>

        <div className={styles.content}>
          {!enabled ? (
            <div className={styles.intro}>
              <span className={styles.introIcon}><Icon name="travel_explore" size={28} /></span>
              <h1>Busca lo que quieras</h1>
              <p>Jugadores, publicaciones, clanes{TOURNAMENTS_ENABLED ? ", torneos" : ""} y recompensas aparecen mientras escribes.</p>
              {history.length ? (
                <div className={styles.history}>
                  <span className={styles.historyTitle}>Búsquedas recientes</span>
                  <div className={styles.chips}>
                    {history.map((item) => (
                      <button type="button" key={item} className={styles.chip} onClick={() => run(item)}>
                        <Icon name="history" size={14} />{item}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          ) : (
            <>
              <div className={styles.status} aria-live="polite">
                {fetching ? "Buscando…" : error ? "No se pudo buscar" : total ? `${total} resultado${total === 1 ? "" : "s"}` : `Sin resultados para “${debounced}”`}
              </div>
              {error ? <ErrorState message={resultError(error)} onRetry={() => { void search.refetch(); void spaces.refetch(); void tournaments.refetch(); }} /> : null}
              {!error && !fetching && total === 0 ? (
                <EmptyState icon="search_off" title="Sin resultados" body={`No encontramos jugadores, publicaciones, clanes${TOURNAMENTS_ENABLED ? ", torneos" : ""} ni recompensas para “${debounced}”.`} />
              ) : null}
              {!error && fetching && total === 0 ? (
                <div className={styles.loading}>
                  <GriidSkeleton width="100%" height={58} />
                  <GriidSkeleton width="100%" height={58} />
                  <GriidSkeleton width="100%" height={58} />
                </div>
              ) : null}
              <div className={styles.results} onClick={() => remember(debounced)}>
                <Section title="Personas" count={users.length}>
                  {users.map((person) => <UserRow key={person.id} person={person} />)}
                </Section>
                <Section title="Publicaciones" count={posts.length}>
                  {posts.map((post) => {
                    const media = post.media?.[0]?.url || post.media_url;
                    return (
                      <Link to={`/p/${post.id}`} className={`${styles.row} ${styles.postRow}`} key={post.id}>
                        {media ? <img className={styles.postMedia} src={postMediaFor(media)} alt="" loading="lazy" /> : <span className={styles.rowIcon}><Icon name="article" size={22} /></span>}
                        <span className={styles.rowCopy}>
                          <span className={styles.postMeta}>
                            <GriidAvatar src={avatarFor(post.author)} alt="" size={20} ring="muted" online={post.author.is_online} profileId={post.author.id} />
                            {post.author?.display_name || "GRIID"}{post.author?.is_verified ? <VerifiedMark size={11} /> : null} · {relative(post.created_at)}
                          </span>
                          <strong className={styles.postBody}>{post.body || "Publicación sin texto"}</strong>
                          <small>{compact(post.likes)} me gusta · {compact(post.comments_count)} comentarios</small>
                        </span>
                        <Icon name="chevron_right" size={18} className={styles.chevron} />
                      </Link>
                    );
                  })}
                </Section>
                <Section title="Clanes y grupos" count={spaceHits.length}>
                  {spaceHits.map((space) => <SpaceRow key={space.id} space={space} />)}
                </Section>
                {TOURNAMENTS_ENABLED ? (
                  <Section title="Torneos" count={tournamentHits.length}>
                    {tournamentHits.map((tournament) => <TournamentRow key={tournament.id} tournament={tournament} />)}
                  </Section>
                ) : null}
                <Section title="Recompensas" count={rewards.length}>
                  {rewards.map((reward) => (
                    <Link to="/wallet?tab=rewards" className={styles.row} key={reward.id}>
                      <span className={styles.rowIcon}><Icon name="redeem" size={22} /></span>
                      <span className={styles.rowCopy}>
                        <strong>{reward.name}</strong>
                        <small>{reward.description || `${compact(reward.cost_credits)} créditos`}</small>
                      </span>
                      <Icon name="chevron_right" size={18} className={styles.chevron} />
                    </Link>
                  ))}
                </Section>
              </div>
            </>
          )}
        </div>
      </div>
    </GriidAppShell>
  );
}
