import React, { useState } from 'react';
import { Booking, Customer } from '../../types';
import { Calendar as CalendarIcon, Clock, CheckCircle, Compass, Users, MapPin } from 'lucide-react';

interface TourCalendarProps {
  bookings: Booking[];
  customers: Customer[];
}

export const TourCalendar: React.FC<TourCalendarProps> = ({ bookings, customers }) => {
  const [filter, setFilter] = useState<'All' | 'Ongoing' | 'Upcoming' | 'Completed'>('All');
  const today = new Date().toISOString().split('T')[0];

  const classifiedBookings = bookings.map((bk) => {
    let status: 'Ongoing' | 'Upcoming' | 'Completed' = 'Upcoming';
    if (bk.startDate <= today && bk.endDate >= today) {
      status = 'Ongoing';
    } else if (bk.endDate < today) {
      status = 'Completed';
    }
    return { ...bk, tourStatus: status };
  });

  const filtered = classifiedBookings.filter((b) => filter === 'All' || b.tourStatus === filter);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Tour Operations Calendar</h2>
          <p className="text-sm text-slate-600">Track ongoing tours, completed journeys, and upcoming client departures.</p>
        </div>
        <div className="flex space-x-2 bg-white p-1 rounded-lg border shadow-sm">
          {(['All', 'Ongoing', 'Upcoming', 'Completed'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setFilter(tab)}
              className={`px-3 py-1.5 text-xs font-semibold rounded-md transition ${
                filter === tab ? 'bg-indigo-600 text-white shadow' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Ongoing Tours Today</p>
            <h3 className="text-2xl font-bold text-indigo-600 mt-1">
              {classifiedBookings.filter((b) => b.tourStatus === 'Ongoing').length}
            </h3>
          </div>
          <div className="bg-indigo-50 text-indigo-600 p-3 rounded-lg">
            <Compass className="w-6 h-6 animate-pulse" />
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Upcoming Departures</p>
            <h3 className="text-2xl font-bold text-amber-600 mt-1">
              {classifiedBookings.filter((b) => b.tourStatus === 'Upcoming').length}
            </h3>
          </div>
          <div className="bg-amber-50 text-amber-600 p-3 rounded-lg">
            <Clock className="w-6 h-6" />
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Completed Tours</p>
            <h3 className="text-2xl font-bold text-emerald-600 mt-1">
              {classifiedBookings.filter((b) => b.tourStatus === 'Completed').length}
            </h3>
          </div>
          <div className="bg-emerald-50 text-emerald-600 p-3 rounded-lg">
            <CheckCircle className="w-6 h-6" />
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
        <h3 className="font-bold text-sm text-slate-900">Tour Schedule & Traveller Manifest</h3>
        <div className="space-y-3">
          {filtered.map((bk) => {
            const cust = customers.find((c) => c.id === bk.customerId);
            return (
              <div key={bk.id} className="p-4 bg-slate-50 rounded-xl border flex flex-col md:flex-row items-start md:items-center justify-between gap-4 text-xs">
                <div className="space-y-1">
                  <div className="flex items-center space-x-3">
                    <span className="font-bold text-slate-900">{bk.bookingReference}</span>
                    <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${
                      bk.tourStatus === 'Ongoing' ? 'bg-indigo-100 text-indigo-800' :
                      bk.tourStatus === 'Upcoming' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'
                    }`}>
                      {bk.tourStatus}
                    </span>
                  </div>
                  <p className="font-semibold text-slate-800">{cust?.name || 'Customer'}</p>
                  <div className="flex items-center space-x-4 text-slate-500">
                    <span className="flex items-center"><MapPin className="w-3.5 h-3.5 mr-1 text-slate-400" /> {bk.destination}</span>
                    <span className="flex items-center"><Users className="w-3.5 h-3.5 mr-1 text-slate-400" /> {bk.travellerCount} Pax</span>
                  </div>
                </div>

                <div className="text-right bg-white p-3 rounded-lg border shadow-sm">
                  <p className="text-slate-500 text-[11px]">Departure Date</p>
                  <p className="font-bold text-slate-900">{bk.startDate}</p>
                  <p className="text-slate-400 text-[10px] mt-0.5">Return: {bk.endDate}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
