import { Section } from "../components/ui";

const SYSTEMS = [
  { name: "ERP", role: "Sales orders & invoices", port: 8101, icon: "◈" },
  { name: "WMS", role: "Warehouse picking & dispatch", port: 8102, icon: "▣" },
  { name: "TMS", role: "Shipments & carrier events", port: 8103, icon: "⇢" },
  { name: "CRM", role: "Customers & service cases", port: 8104, icon: "♙" },
  { name: "Knowledge", role: "Documents & policy search", port: 8105, icon: "▤" },
  { name: "Analytics", role: "Delivery-risk inference", port: 8106, icon: "◔" },
  { name: "EDI", role: "Purchase orders, ASNs & invoices", port: 8107, icon: "⇄" },
];

export function AppsView() {
  return (
    <>
      <Section title="Independent business applications" hint="Open each system's REST API console" />
      <div className="appgrid">
        {SYSTEMS.map((system) => (
          <a
            key={system.name}
            className="card appbox"
            href={`http://localhost:${system.port}/docs`}
            target="_blank"
            rel="noopener"
          >
            <div className="icon" aria-hidden="true">{system.icon}</div>
            <h3>{system.name}</h3>
            <p className="muted">{system.role}</p>
            <p className="small top-gap accent">localhost:{system.port} ↗</p>
          </a>
        ))}
      </div>
    </>
  );
}
