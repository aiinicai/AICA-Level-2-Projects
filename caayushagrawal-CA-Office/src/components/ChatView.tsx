import React, { useState, useEffect } from 'react';
import { User, ChatMessage } from '../types';
import { getStoredUsers, getStoredChats, saveStoredChats } from '../services/store';
import { encryptData, decryptData } from '../services/crypto';
import { MessageSquare, Send, Lock, ShieldCheck, User as UserIcon } from 'lucide-react';

interface ChatViewProps {
  currentUser: User;
}

export const ChatView: React.FC<ChatViewProps> = ({ currentUser }) => {
  const [users] = useState<User[]>(getStoredUsers().filter(u => u.id !== currentUser.id));
  const [selectedUser, setSelectedUser] = useState<User | null>(users[0] || null);
  const [chats, setChats] = useState<ChatMessage[]>(getStoredChats());
  const [messageText, setMessageText] = useState('');
  const [decryptedMessages, setDecryptedMessages] = useState<{ [id: string]: string }>({});

  useEffect(() => {
    // Decrypt messages for selected conversation
    async function decryptAll() {
      if (!selectedUser) return;
      const newDecrypted: { [id: string]: string } = {};
      for (const chat of chats) {
        if (
          (chat.senderId === currentUser.id && chat.receiverId === selectedUser.id) ||
          (chat.senderId === selectedUser.id && chat.receiverId === currentUser.id)
        ) {
          const plain = await decryptData(chat.encryptedContent, chat.iv, 'ca_office_chat_secret');
          newDecrypted[chat.id] = plain;
        }
      }
      setDecryptedMessages(newDecrypted);
    }
    decryptAll();
  }, [chats, selectedUser, currentUser]);

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedUser || !messageText.trim()) return;

    const { encrypted, iv } = await encryptData(messageText, 'ca_office_chat_secret');

    const newMsg: ChatMessage = {
      id: 'chat_' + Date.now(),
      senderId: currentUser.id,
      receiverId: selectedUser.id,
      encryptedContent: encrypted,
      iv,
      timestamp: new Date().toISOString(),
      read: false
    };

    const updated = [...chats, newMsg];
    setChats(updated);
    saveStoredChats(updated);
    setMessageText('');
  };

  const currentConversationChats = chats.filter(c => 
    selectedUser && (
      (c.senderId === currentUser.id && c.receiverId === selectedUser.id) ||
      (c.senderId === selectedUser.id && c.receiverId === currentUser.id)
    )
  );

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden grid grid-cols-1 md:grid-cols-4 min-h-[600px] text-white">
        
        {/* User Sidebar */}
        <div className="border-r border-slate-800 p-4 space-y-3 bg-slate-950/50">
          <div className="flex items-center gap-2 pb-3 border-b border-slate-800">
            <Lock className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">End-to-End Encrypted</span>
          </div>
          <div className="space-y-1">
            {users.map(u => (
              <button
                key={u.id}
                onClick={() => setSelectedUser(u)}
                className={`w-full text-left px-3 py-2.5 rounded-xl text-sm font-medium transition flex items-center gap-3 ${
                  selectedUser?.id === u.id ? 'bg-blue-600 text-white shadow-md' : 'text-slate-300 hover:bg-slate-800'
                }`}
              >
                <div className="w-8 h-8 rounded-full bg-slate-800 flex items-center justify-center font-bold text-xs border border-slate-700">
                  {u.name.charAt(0)}
                </div>
                <div className="truncate">
                  <p className="truncate font-medium">{u.name}</p>
                  <p className="text-[11px] text-slate-400 uppercase">{u.role}</p>
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Chat Window */}
        <div className="md:col-span-3 flex flex-col justify-between bg-slate-900">
          {selectedUser ? (
            <>
              {/* Chat Header */}
              <div className="p-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/30">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-full bg-blue-600/20 text-blue-400 flex items-center justify-center font-bold border border-blue-500/30">
                    {selectedUser.name.charAt(0)}
                  </div>
                  <div>
                    <h3 className="font-bold text-white text-sm">{selectedUser.name}</h3>
                    <p className="text-xs text-emerald-400 flex items-center gap-1">
                      <ShieldCheck className="w-3.5 h-3.5" /> AES-GCM Encrypted in Browser
                    </p>
                  </div>
                </div>
              </div>

              {/* Messages List */}
              <div className="p-6 space-y-4 flex-1 overflow-y-auto max-h-[450px]">
                {currentConversationChats.map(msg => {
                  const isMe = msg.senderId === currentUser.id;
                  const text = decryptedMessages[msg.id] || 'Decrypting...';

                  return (
                    <div key={msg.id} className={`flex ${isMe ? 'justify-end' : 'justify-start'}`}>
                      <div className={`max-w-md rounded-2xl px-4 py-3 space-y-1 shadow-md ${
                        isMe ? 'bg-blue-600 text-white rounded-br-none' : 'bg-slate-800 border border-slate-700 text-slate-200 rounded-bl-none'
                      }`}>
                        <p className="text-sm">{text}</p>
                        <span className={`text-[10px] block text-right ${isMe ? 'text-blue-200' : 'text-slate-400'}`}>
                          {new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      </div>
                    </div>
                  );
                })}
                {currentConversationChats.length === 0 && (
                  <div className="text-center py-20 text-slate-500 text-sm">
                    No encrypted messages yet with {selectedUser.name}. Start a secure conversation!
                  </div>
                )}
              </div>

              {/* Message Input Form */}
              <form onSubmit={handleSendMessage} className="p-4 border-t border-slate-800 bg-slate-950/30 flex gap-3">
                <input
                  type="text"
                  value={messageText}
                  onChange={e => setMessageText(e.target.value)}
                  placeholder={`Type encrypted message to ${selectedUser.name}...`}
                  className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-4 py-3 text-sm text-white focus:outline-none focus:border-blue-500 transition"
                  required
                />
                <button
                  type="submit"
                  className="bg-blue-600 hover:bg-blue-500 text-white px-6 py-3 rounded-xl font-medium text-sm transition shadow-lg shadow-blue-600/20 flex items-center gap-2"
                >
                  <Send className="w-4 h-4" /> Send
                </button>
              </form>
            </>
          ) : (
            <div className="flex items-center justify-center h-full text-slate-500 text-sm">
              Select a staff member or admin to start chatting.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
