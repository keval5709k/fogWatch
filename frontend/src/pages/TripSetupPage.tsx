import { DataState } from '../components/DataState';

export function TripSetupPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold text-white">Monitor a Departure Trip</h1>
      <p className="text-sm text-slate-400">
        Departure airport weather alerts via SNS email subscription. Destination weather is not
        monitored.
      </p>
      <DataState
        variant="unavailable"
        title="Trip creation available after backend API integration"
        description="Trip submission and SNS subscription confirmation will be enabled in Phase 7."
      />
    </div>
  );
}
