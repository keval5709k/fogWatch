import { Link } from 'react-router-dom';

export function NotFoundPage() {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <p className="font-mono text-sm text-sky-400">404</p>
      <h1 className="mt-2 text-2xl font-bold text-white">Page not found</h1>
      <Link
        to="/"
        className="mt-6 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-sky-400"
      >
        Return to Airports
      </Link>
    </div>
  );
}
