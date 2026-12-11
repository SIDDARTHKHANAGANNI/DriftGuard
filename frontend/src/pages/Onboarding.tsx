import { Link } from 'react-router-dom'

export default function Onboarding() {
  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">SDK onboarding</h1>
          <p className="text-slate-400 text-sm">Install the SDK, register a baseline, and start logging predictions.</p>
        </div>
        <Link to="/" className="btn-secondary">Back</Link>
      </div>
      <div className="card space-y-3">
        <h2 className="font-semibold">1. Install</h2>
        <pre className="bg-slate-950 p-3 rounded text-sm overflow-auto"><code>{`cd sdk
pip install -e .`}</code></pre>
      </div>
      <div className="card space-y-3">
        <h2 className="font-semibold">2. Register baseline + log predictions</h2>
        <pre className="bg-slate-950 p-3 rounded text-sm overflow-auto"><code>{`from driftguard_sdk import DriftGuardClient
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier

# train your model
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2)
model = RandomForestClassifier().fit(X_train, y_train)

# create a model in DriftGuard UI first, then paste the API key here
client = DriftGuardClient(base_url="http://localhost:8000", api_key="dg_your_model_api_key")

# upload baseline stats (computed locally from training data)
client.register_model(
    X_train=X_train,
    y_pred_train=model.predict(X_train),
)

# log production predictions
for _, row in X_test.iterrows():
    features = row.to_dict()
    pred = int(model.predict([list(features.values())])[0])
    proba = float(model.predict_proba([list(features.values())])[0][1])
    request_id = client.log(features=features, prediction=pred, proba=proba)
    # later, when label arrives:
    # client.log_label(request_id, label=actual_label)

client.flush()`}</code></pre>
      </div>
      <div className="card space-y-3">
        <h2 className="font-semibold">3. What happens next</h2>
        <ul className="list-disc list-inside text-slate-300 text-sm space-y-1">
          <li>Predictions are stored with timestamps and feature payloads.</li>
          <li>Celery beat runs drift checks on the configured window.</li>
          <li>Drift reports, metric snapshots, alerts, and retrain recommendations appear in the dashboard.</li>
          <li>Ground-truth labels can arrive late; performance metrics are computed when labels are joined.</li>
        </ul>
      </div>
    </div>
  )
}
