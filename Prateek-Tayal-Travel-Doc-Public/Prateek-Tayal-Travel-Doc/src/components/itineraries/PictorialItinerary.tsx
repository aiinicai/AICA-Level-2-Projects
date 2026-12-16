import React, { useState } from 'react';
import { Quotation, CompanySettings } from '../../types';
import { Compass, Calendar, MapPin, Image as ImageIcon, Download, Printer, CheckCircle } from 'lucide-react';

interface PictorialItineraryProps {
  quotations: Quotation[];
  settings: CompanySettings;
}

const destinationPhotos: Record<string, string> = {
  zurich: 'https://images.unsplash.com/photo-1515488764276-beab7607c1e6?auto=format&fit=crop&w=1200&q=80',
  interlaken: 'https://images.unsplash.com/photo-1527668707036-3c0825062a4d?auto=format&fit=crop&w=1200&q=80',
  paris: 'https://images.unsplash.com/photo-1502602898657-3e91760cbb34?auto=format&fit=crop&w=1200&q=80',
  maldives: 'https://images.unsplash.com/photo-1514282401047-d79a71a590e8?auto=format&fit=crop&w=1200&q=80',
  london: 'https://images.unsplash.com/photo-1513635269975-59663e0ac1ad?auto=format&fit=crop&w=1200&q=80',
  dubai: 'https://images.unsplash.com/photo-1512453979798-5ea266f8880c?auto=format&fit=crop&w=1200&q=80',
  default: 'https://images.unsplash.com/photo-1488646953014-85cb44e25828?auto=format&fit=crop&w=1200&q=80',
};

export const PictorialItinerary: React.FC<PictorialItineraryProps> = ({ quotations, settings }) => {
  const [selectedQtId, setSelectedQtId] = useState(quotations[0]?.id || '');
  const selectedQt = quotations.find((q) => q.id === selectedQtId);

  const getPhotoForDestination = (dest: string) => {
    const key = dest.toLowerCase();
    for (const k of Object.keys(destinationPhotos)) {
      if (key.includes(k)) {
        return destinationPhotos[k];
      }
    }
    return destinationPhotos.default;
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Graphical Pictorial Itinerary</h2>
          <p className="text-sm text-slate-600">Visually rich graphical travel brochure with automatic destination imagery.</p>
        </div>
        <button
          onClick={() => window.print()}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Printer className="w-4 h-4" />
          <span>Print / Export Brochure</span>
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
        <div className="max-w-md">
          <label className="block text-xs font-medium text-slate-700 mb-1">Select Quotation</label>
          <select
            value={selectedQtId}
            onChange={(e) => setSelectedQtId(e.target.value)}
            className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
          >
            {quotations.map((qt) => (
              <option key={qt.id} value={qt.id}>
                {qt.quotationNumber} (₹{qt.grandTotal.toLocaleString('en-IN')})
              </option>
            ))}
          </select>
        </div>

        {selectedQt && (
          <div className="space-y-8 pt-4 border-t">
            {/* Hero Cover */}
            <div className="relative rounded-2xl overflow-hidden shadow-lg h-72 bg-slate-900 flex items-end p-8">
              <div className="absolute inset-0">
                <img
                  src={getPhotoForDestination(selectedQt.itinerary)}
                  alt="Destination Hero"
                  className="w-full h-full object-cover opacity-60"
                />
              </div>
              <div className="relative z-10 text-white space-y-2">
                <span className="bg-indigo-600 text-xs font-bold px-3 py-1 rounded-full uppercase tracking-wider">
                  Exclusive Travel Proposal
                </span>
                <h3 className="text-3xl font-extrabold tracking-tight">{settings.companyName}</h3>
                <p className="text-xs text-slate-200">Proposal #{selectedQt.quotationNumber} | Valid Until: {selectedQt.validUntil}</p>
              </div>
            </div>

            {/* Pictorial Timeline Cards */}
            <div className="space-y-6">
              <h4 className="font-bold text-base text-slate-900">Day-by-Day Visual Journey</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {[
                  { day: 1, title: 'Arrival & Scenic Welcome', city: 'Zurich', desc: 'Arrive at Zurich International Airport. Private chauffeured transfer to luxury hotel with welcome dinner.' },
                  { day: 2, title: 'Top of Europe Excursion', city: 'Interlaken', desc: 'Journey through alpine peaks to Jungfraujoch. Breathtaking views of glaciers and ice palaces.' },
                  { day: 3, title: 'Glacier Express Rail Journey', city: 'Zermatt', desc: 'World-renowned scenic train ride through unspoiled natural beauty to the shadow of the Matterhorn.' },
                  { day: 4, title: 'Romantic Paris City Tour', city: 'Paris', desc: 'Evening cruise along the Seine and private tour of iconic Parisian landmarks.' },
                ].map((item, idx) => (
                  <div key={idx} className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm hover:shadow-md transition flex flex-col">
                    <div className="h-48 overflow-hidden relative">
                      <img
                        src={getPhotoForDestination(item.city)}
                        alt={item.city}
                        className="w-full h-full object-cover hover:scale-105 transition duration-500"
                      />
                      <span className="absolute top-3 left-3 bg-slate-900/80 backdrop-blur-md text-white text-xs font-bold px-3 py-1 rounded-full">
                        Day {item.day} - {item.city}
                      </span>
                    </div>
                    <div className="p-5 flex-1 flex flex-col justify-between space-y-3">
                      <div>
                        <h5 className="font-bold text-sm text-slate-900">{item.title}</h5>
                        <p className="text-xs text-slate-600 mt-1">{item.desc}</p>
                      </div>
                      <div className="flex items-center text-[11px] text-indigo-600 font-semibold pt-2 border-t border-slate-100">
                        <MapPin className="w-3.5 h-3.5 mr-1" />
                        <span>Included: 5-Star Hotel Stay & Breakfast</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
