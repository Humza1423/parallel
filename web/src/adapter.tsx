import { type Job, type JobReport } from "./model";
import { adapterScores, validationScores } from "./training";
import { signedBits } from "./bench";

export function AdapterSummary({
  meta,
  report,
}: {
  meta?: Job["meta"];
  report?: JobReport;
}) {
  const validation = validationScores(meta);
  const paired = adapterScores(report);
  const count = report?.total ?? 0;
  const judged = report?.judged ?? 0;
  const needed = Math.max(8, report?.required ?? 0);
  return (
    <>
      {meta && (
        <small className="sample-note">
          {meta.steps} steps · {meta.train_count} training replies ·{" "}
          {meta.holdout_count} held out
        </small>
      )}
      {(validation || paired) && (
        <section className="adapter-loss">
          <h4>Log loss · bits per token</h4>
          {validation && (
            <div className="model-pair">
              <span>Validation</span>
              <span>
                <small>Plain</small>
                {validation.baseline.toFixed(3)}
              </span>
              <span>
                <small>Adapter</small>
                {validation.trained.toFixed(3)}
              </span>
            </div>
          )}
          {paired && (
            <>
              <div className="model-pair">
                <span>Held-out test</span>
                <span>
                  <small>Retrieval</small>
                  {paired.baseline.toFixed(3)}
                </span>
                <span>
                  <small>+ adapter</small>
                  {paired.trained.toFixed(3)}
                </span>
              </div>
              <small>
                {signedBits(paired.delta)} bits per token vs retrieval ·{" "}
                {paired.tokens.toLocaleString()} scored tokens
                {paired.truncated
                  ? " · " + paired.truncated + " shortened"
                  : ""}
              </small>
            </>
          )}
          <small>
            Lower means the model gave the actual replies more probability.
          </small>
        </section>
      )}
      {report && (
        <div className="review-status">
          {judged < count ? (
            <small>
              {judged} of {count} blind comparisons reviewed. Finish to see the
              paired scores.
            </small>
          ) : (
            <>
              {report.wins != null && report.ties != null && (
                <small>
                  Votes · {report.wins} adapter ·{" "}
                  {count - report.wins - report.ties} retrieval · {report.ties}{" "}
                  {report.ties === 1 ? "tie" : "ties"}
                </small>
              )}
              <small>{report.reason}</small>
            </>
          )}
          {count < needed && judged < count && (
            <small>
              Activation unavailable. This test has {count} of {needed} required
              situations.
            </small>
          )}
        </div>
      )}
    </>
  );
}
