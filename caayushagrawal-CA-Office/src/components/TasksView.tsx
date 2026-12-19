import React, { useState } from 'react';
import { User, Task, WorkType, TaskStatus, PriorityLevel } from '../types';
import { getStoredTasks, saveStoredTasks, getStoredUsers, getStoredClients, syncWithAppsScript } from '../services/store';
import { CheckSquare, Plus, AlertCircle, Clock, MessageSquare, Star, CheckCircle, RefreshCw, Filter } from 'lucide-react';

interface TasksViewProps {
  currentUser: User;
}

export const TasksView: React.FC<TasksViewProps> = ({ currentUser }) => {
  const [tasks, setTasks] = useState<Task[]>(getStoredTasks());
  const [users] = useState<User[]>(getStoredUsers());
  const [clients] = useState(getStoredClients());

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [title, setTitle] = useState('');
  const [details, setDetails] = useState('');
  const [clientName, setClientName] = useState('');
  const [workType, setWorkType] = useState<WorkType>('GST');
  const [assigneeId, setAssigneeId] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [priority, setPriority] = useState<PriorityLevel>('High');
  const [isRepeating, setIsRepeating] = useState(false);
  const [repeatFrequency, setRepeatFrequency] = useState<'MONTHLY' | 'QUARTERLY' | 'YEARLY'>('MONTHLY');

  // Filters
  const [filterStatus, setFilterStatus] = useState<string>('ALL');
  const [filterType, setFilterType] = useState<string>('ALL');

  // Comment modal
  const [activeTaskForComment, setActiveTaskForComment] = useState<Task | null>(null);
  const [commentText, setCommentText] = useState('');

  // Rating modal
  const [activeTaskForRating, setActiveTaskForRating] = useState<Task | null>(null);
  const [completionRating, setCompletionRating] = useState(5);
  const [qualityRating, setQualityRating] = useState(5);

  const handleCreateTask = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title || !assigneeId || !dueDate || !clientName) {
      alert('Please fill in all required task fields.');
      return;
    }

    const assignee = users.find(u => u.id === assigneeId);

    // Calculate Risk based on due date
    const daysUntilDue = Math.ceil((new Date(dueDate).getTime() - Date.now()) / (1000 * 3600 * 24));
    let risk: 'High' | 'Moderate' | 'Low' = 'Low';
    if (daysUntilDue <= 2 && priority === 'High') risk = 'High';
    else if (daysUntilDue <= 5) risk = 'Moderate';

    const newTask: Task = {
      id: 'task_' + Date.now(),
      title,
      details,
      clientName,
      workType,
      assigneeId,
      assigneeName: assignee ? assignee.name : 'Unknown',
      assignerId: currentUser.id,
      assignerName: currentUser.name,
      dueDate,
      priority,
      status: 'Not started',
      risk,
      comments: [],
      isRepeating,
      repeatFrequency: isRepeating ? repeatFrequency : undefined,
      createdAt: new Date().toISOString()
    };

    const updated = [newTask, ...tasks];
    setTasks(updated);
    saveStoredTasks(updated);
    syncWithAppsScript('Tasks', newTask);

    setShowCreateModal(false);
    setTitle('');
    setDetails('');
    setClientName('');
    setDueDate('');
    setIsRepeating(false);
  };

  const updateTaskStatus = (taskId: string, newStatus: TaskStatus) => {
    const updated = tasks.map(t => {
      if (t.id === taskId) {
        return { ...t, status: newStatus };
      }
      return t;
    });
    setTasks(updated);
    saveStoredTasks(updated);
  };

  const addComment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeTaskForComment || !commentText.trim()) return;

    const newComment = {
      id: 'c_' + Date.now(),
      userId: currentUser.id,
      userName: currentUser.name,
      text: commentText,
      timestamp: new Date().toISOString()
    };

    const updated = tasks.map(t => {
      if (t.id === activeTaskForComment.id) {
        return { ...t, comments: [...t.comments, newComment] };
      }
      return t;
    });

    setTasks(updated);
    saveStoredTasks(updated);
    setCommentText('');
    setActiveTaskForComment(null);
  };

  const submitRating = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeTaskForRating) return;

    const updated = tasks.map(t => {
      if (t.id === activeTaskForRating.id) {
        return {
          ...t,
          status: 'Completed' as TaskStatus,
          completionRating,
          assignerQualityRating: qualityRating
        };
      }
      return t;
    });

    setTasks(updated);
    saveStoredTasks(updated);
    setActiveTaskForRating(null);
    alert('Task completed and rated successfully.');
  };

  const filteredTasks = tasks.filter(t => {
    if (filterStatus !== 'ALL' && t.status !== filterStatus) return false;
    if (filterType !== 'ALL' && t.workType !== filterType) return false;
    return true;
  });

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
      
      {/* Header & Actions */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 bg-slate-900 border border-slate-800 p-6 rounded-2xl shadow-xl text-white">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Compliance & Practice Task Manager</h2>
          <p className="text-sm text-slate-400 mt-1">Assign, track, and approve statutory filings and client audits.</p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => setShowCreateModal(true)}
            className="bg-blue-600 hover:bg-blue-500 text-white font-medium px-4 py-2.5 rounded-xl shadow-lg shadow-blue-600/20 flex items-center gap-2 text-sm transition"
          >
            <Plus className="w-4 h-4" /> Create Task
          </button>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="flex flex-wrap items-center gap-4 bg-slate-900 border border-slate-800 p-4 rounded-2xl text-white">
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <Filter className="w-4 h-4" /> Filters:
        </div>
        <select
          value={filterStatus}
          onChange={e => setFilterStatus(e.target.value)}
          className="bg-slate-800 border border-slate-700 rounded-xl px-3 py-1.5 text-xs text-white"
        >
          <option value="ALL">All Statuses</option>
          <option value="Not started">Not started</option>
          <option value="In progress">In progress</option>
          <option value="Submitted for review">Submitted for review</option>
          <option value="Completed">Completed</option>
        </select>
        <select
          value={filterType}
          onChange={e => setFilterType(e.target.value)}
          className="bg-slate-800 border border-slate-700 rounded-xl px-3 py-1.5 text-xs text-white"
        >
          <option value="ALL">All Work Types</option>
          <option value="GST">GST</option>
          <option value="Income Tax">Income Tax</option>
          <option value="TDS">TDS</option>
          <option value="Audit">Audit</option>
          <option value="ROC">ROC</option>
          <option value="Accounts">Accounts</option>
          <option value="Other">Other</option>
        </select>
      </div>

      {/* Task Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {filteredTasks.map(task => {
          const daysLeft = Math.ceil((new Date(task.dueDate).getTime() - Date.now()) / (1000 * 3600 * 24));
          const isOverdue = daysLeft < 0 && task.status !== 'Completed';

          return (
            <div key={task.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col justify-between text-white space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs bg-blue-500/20 text-blue-400 border border-blue-500/30 px-2.5 py-1 rounded-full font-semibold">
                    {task.workType}
                  </span>
                  <span className={`text-xs px-2.5 py-1 rounded-full font-semibold ${
                    task.priority === 'High' ? 'bg-red-500/10 text-red-400 border border-red-500/20' : 'bg-slate-800 text-slate-300'
                  }`}>
                    {task.priority} Priority
                  </span>
                </div>

                <div>
                  <h3 className="text-lg font-bold text-white">{task.title}</h3>
                  <p className="text-xs text-blue-300 font-medium mt-0.5">{task.clientName}</p>
                </div>

                <p className="text-xs text-slate-300 line-clamp-2">{task.details}</p>

                <div className="bg-slate-800/60 p-3 rounded-xl border border-slate-700 text-xs space-y-1">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Assignee:</span>
                    <span className="font-medium text-slate-200">{task.assigneeName}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Due Date:</span>
                    <span className={`font-semibold ${isOverdue ? 'text-red-400' : 'text-emerald-400'}`}>
                      {task.dueDate} ({isOverdue ? `${Math.abs(daysLeft)}d overdue` : `${daysLeft}d left`})
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Risk Level:</span>
                    <span className={`font-semibold ${task.risk === 'High' ? 'text-red-400' : 'text-amber-400'}`}>{task.risk} Risk</span>
                  </div>
                </div>
              </div>

              {/* Status & Actions */}
              <div className="pt-3 border-t border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-400">Status:</span>
                  <select
                    value={task.status}
                    onChange={e => updateTaskStatus(task.id, e.target.value as TaskStatus)}
                    className="bg-slate-800 border border-slate-700 rounded-xl px-2 py-1 text-xs text-white"
                  >
                    <option value="Not started">Not started</option>
                    <option value="In progress">In progress</option>
                    <option value="Submitted for review">Submitted for review</option>
                    <option value="Completed">Completed</option>
                  </select>
                </div>

                <div className="flex items-center justify-between gap-2">
                  <button
                    onClick={() => setActiveTaskForComment(task)}
                    className="flex-1 bg-slate-800 hover:bg-slate-700 text-slate-200 py-2 rounded-xl text-xs font-medium flex items-center justify-center gap-1.5 border border-slate-700 transition"
                  >
                    <MessageSquare className="w-3.5 h-3.5" /> Comments ({task.comments.length})
                  </button>
                  {(currentUser.role === 'admin' || currentUser.id === task.assignerId) && task.status !== 'Completed' && (
                    <button
                      onClick={() => setActiveTaskForRating(task)}
                      className="bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-1 transition shadow-md"
                    >
                      <CheckCircle className="w-3.5 h-3.5" /> Approve
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Create Task Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-bold border-b border-slate-800 pb-3">Create Practice Task</h3>
            <form onSubmit={handleCreateTask} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Task Title</label>
                <input
                  type="text"
                  value={title}
                  onChange={e => setTitle(e.target.value)}
                  placeholder="e.g. GSTR-3B Filing for Q3"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Client</label>
                  <select
                    value={clientName}
                    onChange={e => setClientName(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                    required
                  >
                    <option value="">Select Client</option>
                    {clients.map(c => <option key={c.id} value={c.name}>{c.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Work Type</label>
                  <select
                    value={workType}
                    onChange={e => setWorkType(e.target.value as WorkType)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  >
                    <option value="GST">GST</option>
                    <option value="Income Tax">Income Tax</option>
                    <option value="TDS">TDS</option>
                    <option value="Audit">Audit</option>
                    <option value="ROC">ROC</option>
                    <option value="Accounts">Accounts</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Assignee</label>
                  <select
                    value={assigneeId}
                    onChange={e => setAssigneeId(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                    required
                  >
                    <option value="">Select Assignee</option>
                    {users.map(u => <option key={u.id} value={u.id}>{u.name} ({u.role})</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Due Date</label>
                  <input
                    type="date"
                    value={dueDate}
                    onChange={e => setDueDate(e.target.value)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                    required
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Details & Instructions</label>
                <textarea
                  value={details}
                  onChange={e => setDetails(e.target.value)}
                  rows={3}
                  placeholder="Task details and compliance notes..."
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-sm text-white"
                />
              </div>
              <div className="flex items-center gap-3 bg-slate-800 p-3 rounded-xl border border-slate-700">
                <input
                  type="checkbox"
                  id="repeating"
                  checked={isRepeating}
                  onChange={e => setIsRepeating(e.target.checked)}
                  className="w-4 h-4 rounded text-blue-600 bg-slate-700 border-slate-600"
                />
                <label htmlFor="repeating" className="text-xs font-medium text-white">Repeating Task (Monthly/Quarterly/Yearly)</label>
              </div>
              {isRepeating && (
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Repeat Frequency</label>
                  <select
                    value={repeatFrequency}
                    onChange={e => setRepeatFrequency(e.target.value as any)}
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  >
                    <option value="MONTHLY">Monthly</option>
                    <option value="QUARTERLY">Quarterly</option>
                    <option value="YEARLY">Yearly</option>
                  </select>
                </div>
              )}
              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="flex-1 bg-slate-800 hover:bg-slate-700 text-white font-medium py-2.5 rounded-xl text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="flex-1 bg-blue-600 hover:bg-blue-500 text-white font-medium py-2.5 rounded-xl text-sm shadow-lg"
                >
                  Create Task
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Comment Modal */}
      {activeTaskForComment && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-lg font-bold">Comments — {activeTaskForComment.title}</h3>
              <button onClick={() => setActiveTaskForComment(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="space-y-3 max-h-60 overflow-y-auto">
              {activeTaskForComment.comments.map(c => (
                <div key={c.id} className="bg-slate-800 p-3 rounded-xl border border-slate-700 text-xs space-y-1">
                  <div className="flex justify-between font-semibold text-blue-400">
                    <span>{c.userName}</span>
                    <span className="text-slate-500">{new Date(c.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <p className="text-slate-200">{c.text}</p>
                </div>
              ))}
              {activeTaskForComment.comments.length === 0 && <p className="text-xs text-slate-400">No comments yet.</p>}
            </div>
            <form onSubmit={addComment} className="flex gap-2">
              <input
                type="text"
                value={commentText}
                onChange={e => setCommentText(e.target.value)}
                placeholder="Write a comment..."
                className="flex-1 bg-slate-800 border border-slate-700 rounded-xl px-4 py-2 text-xs text-white"
                required
              />
              <button type="submit" className="bg-blue-600 hover:bg-blue-500 text-white px-4 py-2 rounded-xl text-xs font-medium">Send</button>
            </form>
          </div>
        </div>
      )}

      {/* Rating & Approval Modal */}
      {activeTaskForRating && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <h3 className="text-lg font-bold border-b border-slate-800 pb-3">Approve & Rate Task</h3>
            <form onSubmit={submitRating} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Completion Target Rating (1-5)</label>
                <input
                  type="number"
                  min="1"
                  max="5"
                  value={completionRating}
                  onChange={e => setCompletionRating(Number(e.target.value))}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Assigner Quality Rating (1-5)</label>
                <input
                  type="number"
                  min="1"
                  max="5"
                  value={qualityRating}
                  onChange={e => setQualityRating(Number(e.target.value))}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2 text-sm text-white"
                />
              </div>
              <button
                type="submit"
                className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-medium py-2.5 rounded-xl text-sm shadow-lg"
              >
                Approve & Mark Completed
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
