import { Link } from "react-router-dom";
import { AuthAppearanceControl } from "../components/AuthAppearanceControl";
import { usePageTitle } from "../hooks/usePageTitle";

const capabilities = [
  {
    number: "01",
    title: "Route-aware matching",
    description:
      "Evaluate candidate cargo against the vehicle, route, pickup window, capacity, and operating constraints.",
    icon: "route",
  },
  {
    number: "02",
    title: "Fleet and shipment workflows",
    description:
      "Keep company assignments and shipment progress in one place, with role-based access to each workflow.",
    icon: "fleet",
  },
  {
    number: "03",
    title: "Delivery evidence",
    description:
      "Drivers submit delivery documents for company review. A shipment is not marked delivered until the proof is approved.",
    icon: "proof",
  },
] as const;

function CapabilityIcon({ name }: { name: (typeof capabilities)[number]["icon"] }) {
  const paths = {
    route: (
      <>
        <circle cx="6" cy="18" r="2" />
        <circle cx="18" cy="6" r="2" />
        <path d="M8 18h3a4 4 0 0 0 4-4v-4a4 4 0 0 1 4-4" />
      </>
    ),
    fleet: (
      <>
        <path d="M3 6h11v12H3zM14 10h4l3 3v5h-7z" />
        <circle cx="7.5" cy="18" r="1.5" />
        <circle cx="17.5" cy="18" r="1.5" />
      </>
    ),
    proof: (
      <>
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <path d="M14 2v6h6M8 14l2.5 2.5L16 11" />
      </>
    ),
  };

  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

export function LandingPage() {
  usePageTitle("Freight workflows, connected");

  return (
    <div className="landing-page">
      <div className="landing-backdrop" aria-hidden="true" />
      <header className="landing-header">
        <Link className="landing-brand" to="/" aria-label="OptiFreight overview">
          <span className="landing-brand__mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none">
              <path d="M5 23h10V9H5zM15 13h7l5 5v5H15z" />
              <circle cx="10" cy="24" r="2" />
              <circle cx="23" cy="24" r="2" />
            </svg>
          </span>
          <span>OPTIFREIGHT <b>AI</b></span>
        </Link>
        <AuthAppearanceControl />
        <nav className="landing-nav" aria-label="Main">
          <a href="#capabilities">Capabilities</a>
          <a href="#workflow">How it works</a>
          <Link to="/login">Sign in</Link>
          <Link className="landing-nav__cta" to="/register">Get started <span aria-hidden="true">↗</span></Link>
        </nav>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-hero__copy">
            <p className="landing-kicker"><span /> FREIGHT DECISIONS, WITH CONTEXT</p>
            <h1>Make the miles you already drive <em>work harder.</em></h1>
            <p className="landing-hero__lead">
              OptiFreight brings route-aware cargo matching, fleet workflows, and delivery evidence into one connected workspace.
            </p>
            <div className="landing-actions">
              <Link className="landing-button landing-button--primary" to="/register">Create an account <span aria-hidden="true">↗</span></Link>
              <Link className="landing-button landing-button--quiet" to="/login">Sign in</Link>
            </div>
            <p className="landing-note">
              Eligibility stays blocked when required routing or regulatory evidence is unknown.
            </p>
          </div>

          <div className="landing-route-card" aria-label="Freight route overview">
            <div className="landing-route-card__top">
              <span><i /> ROUTE OVERVIEW</span>
            </div>
            <svg className="landing-route-map" viewBox="0 0 560 390" role="img" aria-labelledby="route-title route-desc">
              <title id="route-title">Freight route overview</title>
              <desc id="route-desc">A route connects a depot, a planned stop, and a delivery point.</desc>
              <defs>
                <pattern id="route-grid" width="28" height="28" patternUnits="userSpaceOnUse">
                  <path d="M28 0H0V28" fill="none" stroke="currentColor" strokeOpacity=".08" strokeWidth="1" />
                </pattern>
                <linearGradient id="route-line" x1="92" y1="291" x2="452" y2="100" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#39d9c0" />
                  <stop offset="1" stopColor="#86a4ff" />
                </linearGradient>
              </defs>
              <rect width="560" height="390" fill="url(#route-grid)" />
              <path className="landing-route-map__secondary" d="M26 114C141 160 194 43 287 98s157 115 251 36M39 335c92-39 141-105 218-77 89 32 126-37 270-13" />
              <path className="landing-route-map__path" d="M93 291c67-7 92-72 166-69 70 3 82-107 193-122" />
              <circle className="landing-route-map__pulse" cx="259" cy="222" r="15" />
              <g className="landing-route-map__point" transform="translate(93 291)">
                <circle r="13" /><circle r="4" />
              </g>
              <g className="landing-route-map__point landing-route-map__point--end" transform="translate(452 100)">
                <circle r="13" /><circle r="4" />
              </g>
              <text x="66" y="329">START</text>
              <text x="417" y="72">DELIVERY</text>
              <text className="landing-route-map__label" x="226" y="193">POSSIBLE STOP</text>
            </svg>
            <div className="landing-route-card__bottom">
              <span><i className="landing-dot landing-dot--teal" /> Route context</span>
              <span><i className="landing-dot landing-dot--blue" /> Cargo options</span>
            </div>
          </div>
        </section>

        <section className="landing-capabilities" id="capabilities">
          <div className="landing-section-heading">
            <p className="landing-kicker"><span /> ONE CONNECTED WORKSPACE</p>
            <h2>Built around the real freight workflow.</h2>
          </div>
          <div className="landing-capability-grid">
            {capabilities.map((item) => (
              <article className="landing-capability" key={item.number}>
                <div className="landing-capability__head">
                  <span className="landing-capability__icon"><CapabilityIcon name={item.icon} /></span>
                  <span>{item.number}</span>
                </div>
                <h3>{item.title}</h3>
                <p>{item.description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="landing-workflow" id="workflow">
          <div>
            <p className="landing-kicker"><span /> FROM SEARCH TO PROOF</p>
            <h2>A clearer handoff at every step.</h2>
          </div>
          <ol className="landing-steps">
            <li><span>01</span><div><b>Describe the trip</b><p>Enter the vehicle, route, and available capacity.</p></div></li>
            <li><span>02</span><div><b>Review eligible cargo</b><p>Inspect the match outcome and the evidence behind it.</p></div></li>
            <li><span>03</span><div><b>Close the delivery loop</b><p>Submit proof and let the assigned company reviewer confirm delivery.</p></div></li>
          </ol>
        </section>
      </main>

      <footer className="landing-footer">
        <span>OPTIFREIGHT AI <span aria-hidden="true">·</span> FREIGHT OPERATIONS</span>
        <span>Routes, fleets, and shipments — connected in one workspace.</span>
      </footer>
    </div>
  );
}
