import React from "react";
import { AlertTriangle, Inbox, Lock, RefreshCw, WifiOff } from "lucide-react";

export const LoadingState: React.FC<{ label?: string }> = ({ label = "Loading monitoring data..." }) => (
  <div className="flex flex-col items-center justify-center py-14 px-6 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl">
    <div className="w-8 h-8 border-2 border-teal-600 border-t-transparent rounded-full animate-spin mb-3" />
    <p className="text-sm font-medium text-slate-600 dark:text-slate-300">{label}</p>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center text-center py-12 px-6 bg-white dark:bg-slate-900 border border-dashed border-slate-300 dark:border-slate-700 rounded-xl">
    <div className="w-11 h-11 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-500 dark:text-slate-400 mb-3">
      <Inbox className="w-5 h-5" />
    </div>
    <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
    <p className="text-sm text-slate-500 dark:text-slate-400 max-w-md mt-1">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const ErrorState: React.FC<{
  message: string;
  onRetry?: () => void;
}> = ({ message, onRetry }) => (
  <div className="flex items-start gap-3 p-4 rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800/70 text-rose-900 dark:text-rose-200">
    <AlertTriangle className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
    <div className="flex-1 text-sm">
      <p className="font-semibold">Operation Failed</p>
      <p className="mt-0.5 text-rose-800 dark:text-rose-300">{message}</p>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-white dark:bg-slate-900 border border-rose-300 dark:border-rose-700 text-rose-700 dark:text-rose-300 hover:bg-rose-100 dark:hover:bg-rose-900/40"
      >
        <RefreshCw className="w-3.5 h-3.5" />
        Retry
      </button>
    )}
  </div>
);

export const OfflineState: React.FC<{ onRetry?: () => void }> = ({ onRetry }) => (
  <div className="flex flex-col items-center justify-center text-center py-12 px-6 bg-amber-50/70 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/60 rounded-xl">
    <div className="w-11 h-11 rounded-full bg-amber-100 dark:bg-amber-900/50 flex items-center justify-center text-amber-700 dark:text-amber-300 mb-3">
      <WifiOff className="w-5 h-5" />
    </div>
    <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">Backend API Offline</h3>
    <p className="text-sm text-slate-600 dark:text-slate-300 max-w-md mt-1">
      Cannot connect to the FastAPI monitoring service. Start the backend server on port 8000 and retry.
    </p>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="mt-4 inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold rounded-lg bg-slate-900 dark:bg-teal-600 text-white hover:opacity-90"
      >
        <RefreshCw className="w-4 h-4" />
        Reconnect
      </button>
    )}
  </div>
);

export const PermissionDeniedState: React.FC<{ message?: string }> = ({
  message = "This action requires Campus Administrator privileges. Security Operators can monitor feeds, process videos, review events, and manage alerts.",
}) => (
  <div className="flex items-start gap-3 p-4 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700">
    <Lock className="w-5 h-5 text-slate-600 dark:text-slate-400 shrink-0 mt-0.5" />
    <div className="text-sm">
      <p className="font-semibold text-slate-900 dark:text-slate-100">Permission Restricted (403)</p>
      <p className="text-slate-600 dark:text-slate-400 mt-0.5">{message}</p>
    </div>
  </div>
);
