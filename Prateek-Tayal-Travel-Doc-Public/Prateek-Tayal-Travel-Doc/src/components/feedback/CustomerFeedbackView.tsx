import React, { useState } from 'react';
import { Booking, Customer } from '../../types';
import { Star, MessageSquare, Plus, CheckCircle, ThumbsUp } from 'lucide-react';

export interface CustomerFeedback {
  id: string;
  bookingId: string;
  customerId: string;
  rating: number; // 1 to 5
  npsScore: number; // 0 to 10
  comments: string;
  date: string;
}

interface CustomerFeedbackViewProps {
  feedbacks: CustomerFeedback[];
  bookings: Booking[];
  customers: Customer[];
  onSaveFeedback: (feedback: CustomerFeedback) => void;
}

export const CustomerFeedbackView: React.FC<CustomerFeedbackViewProps> = ({
  feedbacks,
  bookings,
  customers,
  onSaveFeedback,
}) => {
  const [showModal, setShowModal] = useState(false);
  const [selectedBookingId, setSelectedBookingId] = useState(bookings[0]?.id || '');
  const [rating, setRating] = useState(5);
  const [npsScore, setNpsScore] = useState(9);
  const [comments, setComments] = useState('Exceptional service and seamless execution by the team!');

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    const bk = bookings.find((b) => b.id === selectedBookingId);
    if (!bk) return;

    const fb: CustomerFeedback = {
      id: `fb-${Date.now()}`,
      bookingId: bk.id,
      customerId: bk.customerId,
      rating,
      npsScore,
      comments,
      date: new Date().toISOString().split('T')[0],
    };
    onSaveFeedback(fb);
    setShowModal(false);
  };

  const avgRating = feedbacks.length > 0 ? (feedbacks.reduce((s, f) => s + f.rating, 0) / feedbacks.length).toFixed(1) : '5.0';
  const avgNps = feedbacks.length > 0 ? (feedbacks.reduce((s, f) => s + f.npsScore, 0) / feedbacks.length).toFixed(1) : '9.2';

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Customer Feedback & CSAT</h2>
          <p className="text-sm text-slate-600">Client satisfaction ratings, Net Promoter Scores (NPS), and post-trip reviews.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Record Feedback</span>
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Average Star Rating</p>
            <h3 className="text-3xl font-bold text-slate-900 mt-1">{avgRating} / 5.0</h3>
          </div>
          <div className="bg-amber-50 text-amber-600 p-3 rounded-lg flex space-x-1">
            {[1, 2, 3, 4, 5].map((i) => (
              <Star key={i} className="w-5 h-5 fill-current" />
            ))}
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Net Promoter Score (NPS)</p>
            <h3 className="text-3xl font-bold text-emerald-600 mt-1">{avgNps} / 10</h3>
          </div>
          <div className="bg-emerald-50 text-emerald-600 p-3 rounded-lg">
            <ThumbsUp className="w-6 h-6" />
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
        <h3 className="font-bold text-sm text-slate-900">Client Review Log ({feedbacks.length})</h3>
        <div className="space-y-3">
          {feedbacks.map((fb) => {
            const bk = bookings.find((b) => b.id === fb.bookingId);
            const cust = customers.find((c) => c.id === fb.customerId);
            return (
              <div key={fb.id} className="p-4 bg-slate-50 rounded-xl border flex flex-col md:flex-row items-start md:items-center justify-between gap-4 text-xs">
                <div className="space-y-1">
                  <div className="flex items-center space-x-3">
                    <span className="font-bold text-slate-900">{bk?.bookingReference || 'Booking'}</span>
                    <span className="text-slate-500">• {cust?.name || 'Customer'}</span>
                    <div className="flex text-amber-500">
                      {Array.from({ length: fb.rating }).map((_, i) => (
                        <Star key={i} className="w-3.5 h-3.5 fill-current" />
                      ))}
                    </div>
                  </div>
                  <p className="text-slate-700 italic">"{fb.comments}"</p>
                </div>
                <div className="text-right">
                  <span className="bg-emerald-100 text-emerald-800 font-bold px-2.5 py-1 rounded-full text-[11px]">
                    NPS: {fb.npsScore}/10
                  </span>
                  <p className="text-slate-400 text-[10px] mt-1">{fb.date}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Record Customer Feedback</h3>
            <form onSubmit={handleCreate} className="space-y-4 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Select Booking</label>
                <select
                  value={selectedBookingId}
                  onChange={(e) => setSelectedBookingId(e.target.value)}
                  className="w-full border rounded-lg p-2.5"
                >
                  {bookings.map((b) => {
                    const c = customers.find((cust) => cust.id === b.customerId);
                    return (
                      <option key={b.id} value={b.id}>
                        {b.bookingReference} - {c?.name} ({b.destination})
                      </option>
                    );
                  })}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Star Rating (1-5)</label>
                  <input
                    type="number"
                    min="1"
                    max="5"
                    value={rating}
                    onChange={(e) => setRating(Number(e.target.value))}
                    className="w-full border rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">NPS Score (0-10)</label>
                  <input
                    type="number"
                    min="0"
                    max="10"
                    value={npsScore}
                    onChange={(e) => setNpsScore(Number(e.target.value))}
                    className="w-full border rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div>
                <label className="block font-medium text-slate-700 mb-1">Client Comments</label>
                <textarea
                  rows={3}
                  value={comments}
                  onChange={(e) => setComments(e.target.value)}
                  className="w-full border rounded-lg p-2.5"
                ></textarea>
              </div>

              <div className="flex justify-end space-x-3 pt-4 border-t">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow"
                >
                  Save Feedback
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
