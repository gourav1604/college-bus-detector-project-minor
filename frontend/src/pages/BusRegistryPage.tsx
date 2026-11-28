import React, { useCallback, useEffect, useState } from "react";
import { Edit2, Plus, Power, PowerOff, Search, X } from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import type { Bus } from "../api/types";
import { EmptyState, ErrorState, LoadingState, OfflineState, PermissionDeniedState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";

interface BusFormState {
  bus_code: string;
  registration_number: string;
  route_name: string;
  driver_name: string;
  capacity: string;
  notes: string;
}

const EMPTY_FORM: BusFormState = {
  bus_code: "",
  registration_number: "",
  route_name: "",
  driver_name: "",
  capacity: "",
  notes: "",
};

export const BusRegistryPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [buses, setBuses] = useState<Bus[]>([]);
  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<"all" | "true" | "false">("all");
  const [campusFilter, setCampusFilter] = useState("ALL");

  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingBus, setEditingBus] = useState<Bus | null>(null);
  const [form, setForm] = useState<BusFormState>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadBuses = useCallback(async () => {
    setError(null);
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (activeFilter !== "all") params.set("is_active", activeFilter);
    if (campusFilter !== "ALL") params.set("campus_status", campusFilter);

    try {
      const qs = params.toString();
      const rows = await apiRequest<Bus[]>(`/api/buses${qs ? `?${qs}` : ""}`);
      setBuses(rows);
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load bus registry.");
      }
    } finally {
      setLoading(false);
    }
  }, [search, activeFilter, campusFilter]);

  useEffect(() => {
    void loadBuses();
  }, [loadBuses]);

  const openCreateModal = () => {
    setEditingBus(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  };

  const openEditModal = (bus: Bus) => {
    setEditingBus(bus);
    setForm({
      bus_code: bus.bus_code,
      registration_number: bus.registration_number,
      route_name: bus.route_name,
      driver_name: bus.driver_name || "",
      capacity: bus.capacity ? String(bus.capacity) : "",
      notes: bus.notes || "",
    });
    setFormError(null);
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSaving(true);
    try {
      const body = {
        bus_code: form.bus_code.trim(),
        registration_number: form.registration_number.trim(),
        route_name: form.route_name.trim(),
        driver_name: form.driver_name.trim() || null,
        capacity: form.capacity ? Number(form.capacity) : null,
        notes: form.notes.trim() || null,
      };
      if (editingBus) {
        await apiRequest<Bus>(`/api/buses/${editingBus.id}`, {
          method: "PATCH",
          body: JSON.stringify(body),
        });
      } else {
        await apiRequest<Bus>("/api/buses", {
          method: "POST",
          body: JSON.stringify(body),
        });
      }
      setModalOpen(false);
      await loadBuses();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Unable to save bus record.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (bus: Bus) => {
    setError(null);
    try {
      const action = bus.is_active ? "deactivate" : "activate";
      await apiRequest<Bus>(`/api/buses/${bus.id}/${action}`, { method: "POST" });
      await loadBuses();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update bus status.");
    }
  };

  if (loading) return <LoadingState label="Loading bus registry..." />;
  if (offline) return <OfflineState onRetry={() => void loadBuses()} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">Bus Registry</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Manage permanent bus IDs, unique normalized registration plates, and assigned routes
          </p>
        </div>
        {isAdmin && (
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold"
          >
            <Plus className="w-4 h-4" />
            Register New Bus
          </button>
        )}
      </div>

      {!isAdmin && (
        <PermissionDeniedState message="Signed in as Security Operator (read-only registry). Only Campus Administrators can create, edit, or deactivate fleet buses." />
      )}

      {error && <ErrorState message={error} onRetry={() => void loadBuses()} />}

      {/* Search & Filters */}
      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 grid grid-cols-1 md:grid-cols-4 gap-3">
        <div className="md:col-span-2 relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by Bus ID, plate (e.g. MP04AB1234), driver, or route..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm"
          />
        </div>

        <select
          aria-label="Filter by active status"
          value={activeFilter}
          onChange={(e) => setActiveFilter(e.target.value as typeof activeFilter)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
        >
          <option value="all">All Registry Status</option>
          <option value="true">Active Buses Only</option>
          <option value="false">Deactivated Only</option>
        </select>

        <select
          aria-label="Filter by campus presence"
          value={campusFilter}
          onChange={(e) => setCampusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
        >
          <option value="ALL">All Campus Presence</option>
          <option value="INSIDE">Currently Inside</option>
          <option value="OUTSIDE">Currently Outside</option>
          <option value="UNKNOWN">Status Unknown</option>
        </select>
      </div>

      {/* Table */}
      {buses.length === 0 ? (
        <EmptyState
          title="No Buses Found"
          description="No registered buses match your current search or filters."
          action={
            isAdmin ? (
              <button
                type="button"
                onClick={openCreateModal}
                className="px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold"
              >
                Register First Bus
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800 text-xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-4">Bus ID</th>
                  <th className="py-3 px-4">Registration Plate</th>
                  <th className="py-3 px-4">Route</th>
                  <th className="py-3 px-4">Campus Presence</th>
                  <th className="py-3 px-4">Registry Status</th>
                  {isAdmin && <th className="py-3 px-4 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {buses.map((bus) => (
                  <tr key={bus.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-bold text-slate-900 dark:text-white">{bus.bus_code}</td>
                    <td className="py-3 px-4">
                      <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                        {bus.registration_number}
                      </div>
                      <div className="text-[11px] font-mono text-slate-400">
                        Normalized: {bus.normalized_plate}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="text-slate-800 dark:text-slate-200">{bus.route_name}</div>
                      {(bus.driver_name || bus.capacity) && (
                        <div className="text-xs text-slate-500">
                          {bus.driver_name || "Driver unassigned"}
                          {bus.capacity ? ` · ${bus.capacity} seats` : ""}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge value={bus.current_status} />
                      {bus.last_event_at && (
                        <div className="text-[11px] text-slate-400 mt-1 tabular-nums">
                          {new Date(bus.last_event_at).toLocaleString()}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge value={bus.is_active ? "ONLINE" : "OFFLINE"} />
                    </td>
                    {isAdmin && (
                      <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => openEditModal(bus)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleToggleActive(bus)}
                          className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border ${
                            bus.is_active
                              ? "border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/30"
                              : "border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-50 dark:hover:bg-emerald-950/30"
                          }`}
                        >
                          {bus.is_active ? (
                            <>
                              <PowerOff className="w-3.5 h-3.5" /> Deactivate
                            </>
                          ) : (
                            <>
                              <Power className="w-3.5 h-3.5" /> Activate
                            </>
                          )}
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Create / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl shadow-2xl max-w-lg w-full">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-800">
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                {editingBus ? `Edit Bus ${editingBus.bus_code}` : "Register New Campus Bus"}
              </h3>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleSave} className="p-6 space-y-4">
              {formError && (
                <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300">
                  {formError}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="bus-code" className="block text-xs font-semibold mb-1">
                    Permanent Bus ID *
                  </label>
                  <input
                    id="bus-code"
                    required
                    value={form.bus_code}
                    onChange={(e) => setForm({ ...form, bus_code: e.target.value })}
                    placeholder="BUS-005"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm font-mono uppercase"
                  />
                </div>
                <div>
                  <label htmlFor="reg-number" className="block text-xs font-semibold mb-1">
                    Registration Number *
                  </label>
                  <input
                    id="reg-number"
                    required
                    value={form.registration_number}
                    onChange={(e) => setForm({ ...form, registration_number: e.target.value })}
                    placeholder="MP04 AB 1234"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm font-mono uppercase"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="route-name" className="block text-xs font-semibold mb-1">
                  Assigned Route *
                </label>
                <input
                  id="route-name"
                  required
                  value={form.route_name}
                  onChange={(e) => setForm({ ...form, route_name: e.target.value })}
                  placeholder="Route 5 — Indrapuri to SISTEC-R"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="driver-name" className="block text-xs font-semibold mb-1">
                    Driver Name
                  </label>
                  <input
                    id="driver-name"
                    value={form.driver_name}
                    onChange={(e) => setForm({ ...form, driver_name: e.target.value })}
                    placeholder="Optional"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="capacity" className="block text-xs font-semibold mb-1">
                    Seating Capacity
                  </label>
                  <input
                    id="capacity"
                    type="number"
                    min={1}
                    max={150}
                    value={form.capacity}
                    onChange={(e) => setForm({ ...form, capacity: e.target.value })}
                    placeholder="52"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="bus-notes" className="block text-xs font-semibold mb-1">
                  Notes
                </label>
                <textarea
                  id="bus-notes"
                  rows={2}
                  value={form.notes}
                  onChange={(e) => setForm({ ...form, notes: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 rounded-lg text-sm border border-slate-300 dark:border-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-teal-600 hover:bg-teal-700 text-white disabled:opacity-60"
                >
                  {saving ? "Saving..." : editingBus ? "Save Changes" : "Register Bus"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
