import { useState, type FormEvent } from "react";
import type { CasePriority, CaseInput, Customer, Result, ServiceCase } from "../types";
import { Card, KeyValues, Section, StatusTag, Unavailable } from "../components/ui";

interface CrmViewProps {
  orderId: string;
  crm: Result<Customer>;
  cases: Result<ServiceCase[]>;
  onCreateCase: (input: CaseInput) => void;
}

export function CrmView({ orderId, crm, cases, onCreateCase }: CrmViewProps) {
  const customer = crm.data;
  const customerCases = (cases.data ?? []).filter((item) => customer && item.customer_id === customer.id);

  return (
    <>
      <Section title="Customer relationship management" hint="Salesforce-like business domain" />
      {customer ? (
        <Card title={`Account ${customer.id}`}>
          <KeyValues
            items={[
              ["Customer name", customer.name],
              ["Account tier", customer.tier],
              ["Email", customer.contact],
              ["Region", customer.region],
            ]}
          />
        </Card>
      ) : (
        <Unavailable title="CRM" service="the CRM simulator" />
      )}

      <Section title="Service cases" />
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Order</th>
              <th>Subject</th>
              <th>Priority</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {customerCases.map((item) => (
              <tr key={item.id}>
                <td>{item.id}</td>
                <td>{item.order_id}</td>
                <td>{item.subject}</td>
                <td>{item.priority}</td>
                <td><StatusTag value={item.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {customerCases.length === 0 && <p className="muted top-gap">No service cases for this customer yet.</p>}
        {customer && <CaseForm orderId={orderId} customerId={customer.id} onCreateCase={onCreateCase} />}
      </div>
    </>
  );
}

function CaseForm({
  orderId,
  customerId,
  onCreateCase,
}: {
  orderId: string;
  customerId: string;
  onCreateCase: (input: CaseInput) => void;
}) {
  const [subject, setSubject] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    onCreateCase({
      customer_id: customerId,
      order_id: orderId,
      subject: subject.trim(),
      priority: String(form.get("priority")) as CasePriority,
    });
    setSubject("");
  }

  return (
    <form className="formrow" onSubmit={submit}>
      <input
        name="subject"
        required
        minLength={4}
        maxLength={300}
        value={subject}
        onChange={(e) => setSubject(e.target.value)}
        placeholder="Describe a new customer service case"
        aria-label="Case subject"
      />
      <select name="priority" defaultValue="medium" aria-label="Case priority">
        <option value="medium">medium</option>
        <option value="high">high</option>
        <option value="low">low</option>
      </select>
      <button type="submit">Create service case</button>
    </form>
  );
}
