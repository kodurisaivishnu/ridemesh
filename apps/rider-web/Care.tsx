export type Feedback = {
  review?: { stars: number; comment: string } | null;
  support?: {
    category: string;
    message: string;
    reply: string;
    resolved_at: string | null;
  } | null;
};
export function Care({
  trip,
  busy,
  submit,
}: {
  trip: Feedback;
  busy: boolean;
  submit: (action: string, data: object) => void;
}) {
  const { review, support } = trip;
  return (
    <div className="care">
      <details>
        <summary>
          {review ? "Your rating · " + review.stars + " / 5" : "Rate this ride"}
        </summary>
        {review ? (
          <p>{review.comment || "Thanks for rating your ride."}</p>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              submit("review", {
                stars: Number(data.get("stars")),
                comment: data.get("comment"),
              });
            }}
          >
            <label>
              Rating
              <select name="stars" required defaultValue="">
                <option disabled value="">
                  Choose a rating
                </option>
                {[5, 4, 3, 2, 1].map((n) => (
                  <option key={n} value={n}>
                    {n} {n === 1 ? "star" : "stars"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Private review (optional)
              <textarea name="comment" maxLength={500} />
            </label>
            <p>
              Only you and authorized staff can read this. Ratings are final.
            </p>
            <button className="primary" disabled={busy}>
              Submit rating
            </button>
          </form>
        )}
      </details>
      <details>
        <summary>
          {support
            ? "Support · " + (support.resolved_at ? "Resolved" : "Open")
            : "Get help with this ride"}
        </summary>
        {support ? (
          <>
            <p>{support.message}</p>
            {support.reply && (
              <div role="status">
                <b>Support reply</b>
                <p>{support.reply}</p>
              </div>
            )}
          </>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit(
                "support",
                Object.fromEntries(new FormData(e.currentTarget)),
              );
            }}
          >
            <label>
              Topic
              <select name="category">
                <option value="FARE">Fare dispute</option>
                <option value="SERVICE">Ride experience</option>
                <option value="LOST">Lost item</option>
              </select>
            </label>
            <label>
              What happened?
              <textarea name="message" required maxLength={1000} />
            </label>
            <p>
              One case per ride. Leave out sensitive details. Opening a case
              does not refund the fare.
            </p>
            <button className="primary" disabled={busy}>
              Send to support
            </button>
          </form>
        )}
      </details>
    </div>
  );
}
