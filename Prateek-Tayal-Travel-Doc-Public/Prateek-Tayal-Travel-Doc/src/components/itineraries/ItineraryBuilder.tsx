import React, { useState } from 'react';
import { Quotation, CompanySettings } from '../../types';
import { Compass, Calendar, Plus, MapPin, Download, Trash2, Clock, CheckCircle } from 'lucide-react';

interface ItineraryDay {
  dayNumber: number;
  title: string;
  destination: string;
  activities: string;
  hotelAccommodation: string;
  mealsIncluded: { breakfast: boolean; lunch: boolean; dinner: boolean };
}

interface ItineraryBuilderProps {
  quotations: Quotation[];
  settings: CompanySettings;
  onUpdateItinerary: (quotationId: string, days: ItineraryDay[]) => void;
}

export const ItineraryBuilder: React.FC<ItineraryBuilderProps> = ({
  quotations,
  settings,
  onUpdateItinerary,
}) => {
  const [selectedQtId, setSelectedQtId] = useState(quotations[0]?.id || '');
  const selectedQt = quotations.find((q) => q.id === selectedQtId);

  const [days, setDays] = useState<ItineraryDay[]>([
    {
      dayNumber: 1,
      title: 'Arrival & Welcome Dinner',
      destination: 'Zurich',
      activities: 'Arrive at Zurich airport, private chauffeured transfer to 5-star hotel. Evening welcome dinner by the lake.',
      hotelAccommodation: 'Baur au Lac, Zurich',
      mealsIncluded: { breakfast: false, lunch: false, dinner: true },
    },
    {
      dayNumber: 2,
      title: 'Alpine Glacier Excursion',
      destination: 'Interlaken / Jungfraujoch',
      activities: 'Scenic train journey to Top of Europe (Jungfraujoch). Explore ice palace and panoramic viewing platform.',
      hotelAccommodation: 'Victoria-Jungfrau Grand Hotel, Interlaken',
      mealsIncluded: { breakfast: true, lunch: false, dinner: true },
    },
  ]);

  const handleAddDay = () => {
    setDays([
      ...days,
      {
        dayNumber: days.length + 1,
        title: `Day ${days.length + 1} Exploration`,
        destination: 'Destination',
        activities: 'Guided sightseeing and leisure time.',
        hotelAccommodation: 'Luxury Hotel',
        mealsIncluded: { breakfast: true, lunch: false, dinner: false },
      },
    ]);
  };

  const handleUpdateDay = (index: number, field: string, val: any) => {
    const updated = [...days];
    updated[index] = { ...updated[index], [field]: val };
    setDays(updated);
  };

  const handleSave = () => {
    if (selectedQtId) {
      onUpdateItinerary(selectedQtId, days);
      alert('Itinerary updated successfully!');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Day-by-Day Itinerary Builder</h2>
          <p className="text-sm text-slate-600">Design detailed client itineraries with activities, hotels, and meal plans for quotations.</p>
        </div>
        <button
          onClick={handleSave}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <CheckCircle className="w-4 h-4" />
          <span>Save Itinerary</span>
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
        <div className="max-w-md">
          <label className="block text-xs font-medium text-slate-700 mb-1">Select Quotation / Proposal</label>
          <select
            value={selectedQtId}
            onChange={(e) => setSelectedQtId(e.target.value)}
            className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
          >
            {quotations.map((qt) => (
              <option key={qt.id} value={qt.id}>
                {qt.quotationNumber} (Total: ₹{qt.grandTotal.toLocaleString('en-IN')})
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-4 pt-4 border-t">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-sm text-slate-900">Daily Itinerary Schedule ({days.length} Days)</h3>
            <button
              onClick={handleAddDay}
              className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-3 py-1.5 rounded-lg shadow flex items-center space-x-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Day</span>
            </button>
          </div>

          <div className="space-y-4">
            {days.map((day, idx) => (
              <div key={idx} className="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <span className="bg-indigo-600 text-white text-xs font-bold px-2.5 py-1 rounded-lg">
                      Day {day.dayNumber}
                    </span>
                    <input
                      type="text"
                      value={day.title}
                      onChange={(e) => handleUpdateDay(idx, 'title', e.target.value)}
                      className="text-xs font-bold text-slate-900 bg-white border border-slate-200 rounded px-2 py-1"
                      placeholder="Day Title"
                    />
                  </div>
                  <div className="flex items-center space-x-2">
                    <MapPin className="w-3.5 h-3.5 text-slate-400" />
                    <input
                      type="text"
                      value={day.destination}
                      onChange={(e) => handleUpdateDay(idx, 'destination', e.target.value)}
                      className="text-xs text-slate-700 bg-white border border-slate-200 rounded px-2 py-1"
                      placeholder="Destination"
                    />
                    <button
                      onClick={() => setDays(days.filter((_, i) => i !== idx))}
                      className="text-rose-600 p-1 hover:bg-rose-50 rounded"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div>
                    <label className="block font-medium text-slate-700 mb-1">Activities & Sightseeing</label>
                    <textarea
                      rows={2}
                      value={day.activities}
                      onChange={(e) => handleUpdateDay(idx, 'activities', e.target.value)}
                      className="w-full border rounded p-2 bg-white"
                      placeholder="Activities summary..."
                    ></textarea>
                  </div>
                  <div className="space-y-2">
                    <div>
                      <label className="block font-medium text-slate-700 mb-1">Hotel Accommodation</label>
                      <input
                        type="text"
                        value={day.hotelAccommodation}
                        onChange={(e) => handleUpdateDay(idx, 'hotelAccommodation', e.target.value)}
                        className="w-full border rounded p-2 bg-white"
                        placeholder="Hotel name"
                      />
                    </div>
                    <div>
                      <label className="block font-medium text-slate-700 mb-1">Meals Included</label>
                      <div className="flex space-x-4 pt-1">
                        <label className="flex items-center space-x-1 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={day.mealsIncluded.breakfast}
                            onChange={(e) => handleUpdateDay(idx, 'mealsIncluded', { ...day.mealsIncluded, breakfast: e.target.checked })}
                          />
                          <span>Breakfast</span>
                        </label>
                        <label className="flex items-center space-x-1 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={day.mealsIncluded.lunch}
                            onChange={(e) => handleUpdateDay(idx, 'mealsIncluded', { ...day.mealsIncluded, lunch: e.target.checked })}
                          />
                          <span>Lunch</span>
                        </label>
                        <label className="flex items-center space-x-1 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={day.mealsIncluded.dinner}
                            onChange={(e) => handleUpdateDay(idx, 'mealsIncluded', { ...day.mealsIncluded, dinner: e.target.checked })}
                          />
                          <span>Dinner</span>
                        </label>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
