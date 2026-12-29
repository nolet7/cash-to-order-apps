import type { Result, WarehouseOrder } from "../types";
import { Card, KeyValues, Section, Unavailable } from "../components/ui";

interface WarehouseViewProps {
  result: Result<WarehouseOrder>;
  onDispatch: () => void;
}

export function WarehouseView({ result, onDispatch }: WarehouseViewProps) {
  const warehouse = result.data;
  return (
    <>
      <Section title="Warehouse management" hint="Manhattan-like business domain" />
      {warehouse ? (
        <Card title={`Fulfillment for ${warehouse.id}`}>
          <KeyValues
            items={[
              ["Warehouse", warehouse.warehouse],
              ["SKU", warehouse.sku],
              ["Allocated units", warehouse.allocated],
              ["Picked units", warehouse.picked],
              ["Packed units", warehouse.packed],
              ["Dispatched", warehouse.dispatched ? "Yes" : "No"],
            ]}
          />
          <div className="formrow">
            <button type="button" onClick={onDispatch} disabled={warehouse.dispatched}>
              Dispatch fully picked order
            </button>
          </div>
          <p className="muted small top-gap">
            Dispatch is refused until every allocated unit is picked. Requires an operations or commercial manager account.
          </p>
        </Card>
      ) : (
        <Unavailable title="WMS" service="the WMS simulator" />
      )}
    </>
  );
}
