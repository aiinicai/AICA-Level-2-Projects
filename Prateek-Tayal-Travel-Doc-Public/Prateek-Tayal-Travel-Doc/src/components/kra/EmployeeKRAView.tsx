import React from 'react';
import { Enquiry, Booking, UserProfile } from '../../types';
import { Award, TrendingUp, Star, Clock, Zap, CheckCircle } from 'lucide-react';

interface EmployeeKRAViewProps {
  enquiries: Enquiry[];
  bookings: Booking[];
}

export const EmployeeKRAView: React.FC<EmployeeKRAViewProps> = ({ enquiries, bookings }) => {
  const executives = [
    { name: 'Demo Executive A', role: 'Senior Travel Consultant', enquiries: 18, bookings: 12, rev: 1850000, avgRating: 4.9, responseTimeMins: 14, tatHours: 3.5 },
    { name: 'Demo Executive B', role: 'Travel Executive', enquiries: 14, bookings: 8, rev: 1100000, avgRating: 4.7, responseTimeMins: 22, tatHours: 4.8 },
    { name: 'Demo Reviewer C', role: 'Operations Lead', enquiries: 10, bookings: 7, rev: 950000, avgRating: 4.8, responseTimeMins: 18, tatHours: 2.9 },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Employee KRA & Performance Scorecard</h2>
          <p className="text-sm text-slate-600">Key Result Areas: conversion rates, customer feedback, tour profitability, query response time, and conversion TAT.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6">
        {executives.map((exec, idx) => {
          const conversionRate = ((exec.bookings / exec.enquiries) * 100).toFixed(1);
          return (
            <div key={idx} className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
              <div className="flex items-center justify-between border-b pb-4">
                <div className="flex items-center space-x-3">
                  <div className="bg-indigo-600 text-white p-3 rounded-xl font-bold text-base flex items-center justify-center">
                    <Award className="w-6 h-6" />
                  </div>
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">{exec.name}</h3>
                    <p className="text-xs text-slate-500">{exec.role}</p>
                  </div>
                </div>
                <div className="bg-emerald-50 text-emerald-700 px-4 py-2 rounded-xl border border-emerald-200 text-right">
                  <p className="text-[11px] text-emerald-600 font-medium">Overall KRA Rating</p>
                  <p className="text-xl font-extrabold">94.5 / 100 (Grade A+)</p>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 text-xs">
                <div className="bg-slate-50 p-3 rounded-lg border">
                  <span className="text-slate-500 flex items-center"><TrendingUp className="w-3.5 h-3.5 mr-1 text-indigo-600" /> Conversion Rate</span>
                  <p className="text-lg font-bold text-slate-900 mt-1">{conversionRate}%</p>
                  <p className="text-[10px] text-slate-400">{exec.bookings} booked / {exec.enquiries} leads</p>
                </div>

                <div className="bg-slate-50 p-3 rounded-lg border">
                  <span className="text-slate-500 flex items-center"><Star className="w-3.5 h-3.5 mr-1 text-amber-500" /> Customer CSAT</span>
                  <p className="text-lg font-bold text-slate-900 mt-1">{exec.avgRating} / 5.0</p>
                  <p className="text-[10px] text-slate-400">Based on client feedback</p>
                </div>

                <div className="bg-slate-50 p-3 rounded-lg border">
                  <span className="text-slate-500 flex items-center"><Award className="w-3.5 h-3.5 mr-1 text-emerald-600" /> Revenue Generated</span>
                  <p className="text-lg font-bold text-slate-900 mt-1">₹{exec.rev.toLocaleString('en-IN')}</p>
                  <p className="text-[10px] text-slate-400">High profit margin</p>
                </div>

                <div className="bg-slate-50 p-3 rounded-lg border">
                  <span className="text-slate-500 flex items-center"><Zap className="w-3.5 h-3.5 mr-1 text-blue-600" /> Response Time</span>
                  <p className="text-lg font-bold text-slate-900 mt-1">{exec.responseTimeMins} mins</p>
                  <p className="text-[10px] text-slate-400">Avg query reply speed</p>
                </div>

                <div className="bg-slate-50 p-3 rounded-lg border">
                  <span className="text-slate-500 flex items-center"><Clock className="w-3.5 h-3.5 mr-1 text-purple-600" /> Conversion TAT</span>
                  <p className="text-lg font-bold text-slate-900 mt-1">{exec.tatHours} hrs</p>
                  <p className="text-[10px] text-slate-400">Quote-to-booking turnaround</p>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
