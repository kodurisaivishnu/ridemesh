import { useState } from "react";

type Receipt = {
  trip_id: string;
  payment_id: string;
  status: "CAPTURED" | "REFUNDED" | "PENDING" | "FAILED";
  fare_minor: number;
  driver_minor: number;
  bonus_minor: number;
  fee_minor: number;
  attempts: number;
  captured_at: string | null;
  refunded_at: string | null;
  error_code: string | null;
};
export type Summary = {
  rides: Receipt[];
  earnings: Receipt[];
  wallet: {
    rewards_minor: number;
    balance_minor: number;
    transactions: {
      operation: string;
      amount: number;
      posted_at: string;
      trip_id: string | null;
    }[];
  };
  totals: { bonuses: number; earned: number; reversed: number; net: number };
};
const money = (amount: number) => "₹" + (amount / 100).toFixed(2);
const status = {
  CAPTURED: "Paid",
  REFUNDED: "Refunded",
  PENDING: "Processing",
  FAILED: "Failed",
};

export function PaymentCard({
  item,
  busy,
  change,
}: {
  item: Receipt;
  busy: boolean;
  change?: (operation: string) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const lines = [
    ["Trip", item.trip_id],
    ["Payment", item.payment_id],
    ["Status", status[item.status]],
    ["Fare", money(item.fare_minor)],
    ["Driver share", money(item.driver_minor)],
    ...(item.bonus_minor
      ? [["Included stop bonus", money(item.bonus_minor)]]
      : []),
    ["Platform fee", money(item.fee_minor)],
    ...(item.captured_at ? [["Captured", item.captured_at]] : []),
    ...(item.refunded_at
      ? [
          ["Refunded", item.refunded_at],
          ["Reversal", "−" + money(item.fare_minor)],
        ]
      : []),
    ["Net fare", money(item.status === "CAPTURED" ? item.fare_minor : 0)],
  ];
  const text = [
    "RideMesh · Mock payment receipt",
    "No real money transferred",
    "",
    ...lines.map(([k, v]) => k + " — " + v),
  ].join("\n");
  return (
    <details className="receipt">
      <summary>
        {change ? "Receipt" : "Ride " + item.trip_id.slice(0, 8)} ·{" "}
        {status[item.status]} ·{" "}
        {money(change ? item.fare_minor : item.driver_minor)}
      </summary>
      <small>Demo payment</small>
      {lines.map(([label, value]) => (
        <div key={label}>
          <span>{label}</span>
          <b>{value}</b>
        </div>
      ))}
      {item.error_code && (
        <p>
          Mock gateway · {item.error_code} · Attempt {item.attempts}/3
        </p>
      )}
      {item.captured_at && (
        <a
          className="link"
          href={"data:text/plain;charset=utf-8," + encodeURIComponent(text)}
          download={"RideMesh-" + item.trip_id + ".txt"}
        >
          Download receipt
        </a>
      )}
      {change && item.status === "FAILED" && (
        <button
          className="link"
          disabled={busy}
          onClick={() => change("retry")}
        >
          Retry payment
        </button>
      )}
      {change &&
        item.status === "CAPTURED" &&
        (confirming ? (
          <p>
            Reverse the full fare and driver earnings?{" "}
            <button
              className="link"
              disabled={busy}
              onClick={() => change("refund")}
            >
              Confirm refund
            </button>{" "}
            <button
              className="link"
              disabled={busy}
              onClick={() => setConfirming(false)}
            >
              Keep payment
            </button>
          </p>
        ) : (
          <button
            className="link cancel"
            disabled={busy}
            onClick={() => setConfirming(true)}
          >
            Refund demo fare
          </button>
        ))}
    </details>
  );
}

export function Earnings({ summary }: { summary: Summary }) {
  return (
    <div className="earnings">
      <small>Driver earnings · Demo</small>
      <h2>{money(summary.totals.net)}</h2>
      <p>
        Earned {money(summary.totals.earned)} · Reversed{" "}
        {money(summary.totals.reversed)} · Net bonuses{" "}
        {money(summary.totals.bonuses)}
      </p>
      {summary.earnings.map((item) => (
        <PaymentCard key={item.payment_id} item={item} busy={false} />
      ))}
    </div>
  );
}

export function Wallet({
  wallet,
  busy,
  add,
}: {
  wallet: Summary["wallet"];
  busy: boolean;
  add: () => void;
}) {
  return (
    <details className="wallet">
      <summary>Demo wallet · {money(wallet.balance_minor)}</summary>
      <p>
        ₹5 cashback per paid ride · {money(wallet.rewards_minor)} net rewards
        included. Refunds reverse cashback. <br /> Fares debit this balance
        automatically. A negative balance is allowed. No real payments.
      </p>
      <button className="link" disabled={busy} onClick={add}>
        Add ₹500 demo credit
      </button>
      <p>Latest transactions · up to 100</p>
      {wallet.transactions.map((row, i) => (
        <div key={i}>
          <span>
            {row.operation === "REWARD"
              ? "Ride cashback"
              : row.operation === "REVERSAL"
                ? "Cashback reversal"
                : row.operation === "TOP_UP"
                  ? "Demo credit"
                  : row.operation === "REFUND"
                    ? "Refund"
                    : "Ride fare"}{" "}
            {row.trip_id?.slice(0, 8)}
            <br />
            <small>{new Date(row.posted_at).toLocaleString()}</small>
          </span>
          <b>{money(row.amount)}</b>
        </div>
      ))}
    </details>
  );
}
