export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[]

export type Database = {
  // Allows to automatically instantiate createClient with right options
  // instead of createClient<Database, { PostgrestVersion: 'XX' }>(URL, KEY)
  __InternalSupabase: {
    PostgrestVersion: "17.1"
  }
  public: {
    Tables: {
      activity_daily: {
        Row: {
          active_minutes: number
          date: string
          id: string
          idle_minutes: number
          neutral_minutes: number
          nonwork_minutes: number
          personal_mail_flags: number
          staff_id: string
          top_apps: NonNullable<Json>
          top_domains: NonNullable<Json>
          work_minutes: number
        }
        ComputedFields: never
        Insert: {
          active_minutes?: number
          date: string
          id?: string
          idle_minutes?: number
          neutral_minutes?: number
          nonwork_minutes?: number
          personal_mail_flags?: number
          staff_id: string
          top_apps?: NonNullable<Json>
          top_domains?: NonNullable<Json>
          work_minutes?: number
        }
        Update: {
          active_minutes?: number
          date?: string
          id?: string
          idle_minutes?: number
          neutral_minutes?: number
          nonwork_minutes?: number
          personal_mail_flags?: number
          staff_id?: string
          top_apps?: NonNullable<Json>
          top_domains?: NonNullable<Json>
          work_minutes?: number
        }
        Relationships: [
          {
            foreignKeyName: "activity_daily_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      activity_events: {
        Row: {
          active: boolean
          app: string | null
          category: string
          device_id: string | null
          domain: string | null
          id: number
          seconds: number
          staff_id: string
          ts: string
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          app?: string | null
          category?: string
          device_id?: string | null
          domain?: string | null
          id?: never
          seconds?: number
          staff_id: string
          ts: string
        }
        Update: {
          active?: boolean
          app?: string | null
          category?: string
          device_id?: string | null
          domain?: string | null
          id?: never
          seconds?: number
          staff_id?: string
          ts?: string
        }
        Relationships: [
          {
            foreignKeyName: "activity_events_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      allocation_overrides: {
        Row: {
          by_user: string | null
          chosen_id: string | null
          created_at: string | null
          id: string
          reason: string | null
          suggested_id: string | null
          task_id: string
        }
        ComputedFields: never
        Insert: {
          by_user?: string | null
          chosen_id?: string | null
          created_at?: string | null
          id?: string
          reason?: string | null
          suggested_id?: string | null
          task_id: string
        }
        Update: {
          by_user?: string | null
          chosen_id?: string | null
          created_at?: string | null
          id?: string
          reason?: string | null
          suggested_id?: string | null
          task_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "allocation_overrides_task_id_fkey"
            columns: ["task_id"]
            isOneToOne: false
            referencedRelation: "tasks"
            referencedColumns: ["id"]
          },
        ]
      }
      attendance: {
        Row: {
          check_in: string | null
          check_out: string | null
          date: string
          id: string
          is_field: boolean
          lat: number | null
          lng: number | null
          note: string | null
          staff_id: string
        }
        ComputedFields: never
        Insert: {
          check_in?: string | null
          check_out?: string | null
          date?: string
          id?: string
          is_field?: boolean
          lat?: number | null
          lng?: number | null
          note?: string | null
          staff_id?: string
        }
        Update: {
          check_in?: string | null
          check_out?: string | null
          date?: string
          id?: string
          is_field?: boolean
          lat?: number | null
          lng?: number | null
          note?: string | null
          staff_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "attendance_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      category_rules: {
        Row: {
          category: string
          id: string
          match_type: string
          pattern: string
        }
        ComputedFields: never
        Insert: {
          category: string
          id?: string
          match_type: string
          pattern: string
        }
        Update: {
          category?: string
          id?: string
          match_type?: string
          pattern?: string
        }
        Relationships: []
      }
      client_services: {
        Row: {
          active: boolean
          client_id: string
          compliance_item_id: string
          fixed_fee: number
          id: string
          standard_hours_override: number | null
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          client_id: string
          compliance_item_id: string
          fixed_fee?: number
          id?: string
          standard_hours_override?: number | null
        }
        Update: {
          active?: boolean
          client_id?: string
          compliance_item_id?: string
          fixed_fee?: number
          id?: string
          standard_hours_override?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "client_services_client_id_fkey"
            columns: ["client_id"]
            isOneToOne: false
            referencedRelation: "clients"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "client_services_compliance_item_id_fkey"
            columns: ["compliance_item_id"]
            isOneToOne: false
            referencedRelation: "compliance_items"
            referencedColumns: ["id"]
          },
        ]
      }
      clients: {
        Row: {
          active: boolean
          cin: string | null
          city: string | null
          complexity: string
          constitution: string
          contact_person: string | null
          created_at: string | null
          email: string | null
          gstin: string | null
          id: string
          industry: string | null
          is_demo: boolean
          name: string
          pan: string | null
          phone: string | null
          prev_year_turnover: number | null
          tan: string | null
          turnover_fy: string | null
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          cin?: string | null
          city?: string | null
          complexity?: string
          constitution?: string
          contact_person?: string | null
          created_at?: string | null
          email?: string | null
          gstin?: string | null
          id?: string
          industry?: string | null
          is_demo?: boolean
          name: string
          pan?: string | null
          phone?: string | null
          prev_year_turnover?: number | null
          tan?: string | null
          turnover_fy?: string | null
        }
        Update: {
          active?: boolean
          cin?: string | null
          city?: string | null
          complexity?: string
          constitution?: string
          contact_person?: string | null
          created_at?: string | null
          email?: string | null
          gstin?: string | null
          id?: string
          industry?: string | null
          is_demo?: boolean
          name?: string
          pan?: string | null
          phone?: string | null
          prev_year_turnover?: number | null
          tan?: string | null
          turnover_fy?: string | null
        }
        Relationships: []
      }
      compliance_items: {
        Row: {
          active: boolean
          checklist: NonNullable<Json>
          code: string
          due_dates: string[] | null
          due_day: number | null
          due_month_offset: number
          form: string | null
          frequency: string
          id: string
          lead_days: number
          name: string
          notes: string | null
          standard_hours: number
          task_type: string
          team_id: string | null
          updated_at: string | null
          updated_by: string | null
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          checklist?: NonNullable<Json>
          code: string
          due_dates?: string[] | null
          due_day?: number | null
          due_month_offset?: number
          form?: string | null
          frequency: string
          id?: string
          lead_days?: number
          name: string
          notes?: string | null
          standard_hours?: number
          task_type?: string
          team_id?: string | null
          updated_at?: string | null
          updated_by?: string | null
        }
        Update: {
          active?: boolean
          checklist?: NonNullable<Json>
          code?: string
          due_dates?: string[] | null
          due_day?: number | null
          due_month_offset?: number
          form?: string | null
          frequency?: string
          id?: string
          lead_days?: number
          name?: string
          notes?: string | null
          standard_hours?: number
          task_type?: string
          team_id?: string | null
          updated_at?: string | null
          updated_by?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "compliance_items_team_id_fkey"
            columns: ["team_id"]
            isOneToOne: false
            referencedRelation: "teams"
            referencedColumns: ["id"]
          },
        ]
      }
      devices: {
        Row: {
          api_key_hash: string
          created_at: string | null
          id: string
          last_seen_at: string | null
          name: string
          staff_id: string | null
        }
        ComputedFields: never
        Insert: {
          api_key_hash: string
          created_at?: string | null
          id?: string
          last_seen_at?: string | null
          name: string
          staff_id?: string | null
        }
        Update: {
          api_key_hash?: string
          created_at?: string | null
          id?: string
          last_seen_at?: string | null
          name?: string
          staff_id?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "devices_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      engine_runs: {
        Row: {
          created_count: number
          id: string
          month: string
          note: string | null
          run_at: string
          run_by: string | null
        }
        ComputedFields: never
        Insert: {
          created_count?: number
          id?: string
          month: string
          note?: string | null
          run_at?: string
          run_by?: string | null
        }
        Update: {
          created_count?: number
          id?: string
          month?: string
          note?: string | null
          run_at?: string
          run_by?: string | null
        }
        Relationships: []
      }
      head_ratings: {
        Row: {
          id: string
          month: string
          rated_by: string | null
          rating: number
          staff_id: string
        }
        ComputedFields: never
        Insert: {
          id?: string
          month: string
          rated_by?: string | null
          rating: number
          staff_id: string
        }
        Update: {
          id?: string
          month?: string
          rated_by?: string | null
          rating?: number
          staff_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "head_ratings_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      holidays: {
        Row: {
          date: string
          id: string
          name: string
        }
        ComputedFields: never
        Insert: {
          date: string
          id?: string
          name: string
        }
        Update: {
          date?: string
          id?: string
          name?: string
        }
        Relationships: []
      }
      leave_requests: {
        Row: {
          created_at: string | null
          days: number
          decided_by: string | null
          from_date: string
          id: string
          leave_type: string
          reason: string | null
          staff_id: string
          status: string
          to_date: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string | null
          days?: number
          decided_by?: string | null
          from_date: string
          id?: string
          leave_type: string
          reason?: string | null
          staff_id?: string
          status?: string
          to_date: string
        }
        Update: {
          created_at?: string | null
          days?: number
          decided_by?: string | null
          from_date?: string
          id?: string
          leave_type?: string
          reason?: string | null
          staff_id?: string
          status?: string
          to_date?: string
        }
        Relationships: [
          {
            foreignKeyName: "leave_requests_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      message_outbox: {
        Row: {
          channel: string
          created_at: string
          id: string
          payload: NonNullable<Json>
          recipient: string | null
          recipient_user: string | null
          status: string
          template: string
        }
        ComputedFields: never
        Insert: {
          channel: string
          created_at?: string
          id?: string
          payload?: NonNullable<Json>
          recipient?: string | null
          recipient_user?: string | null
          status?: string
          template: string
        }
        Update: {
          channel?: string
          created_at?: string
          id?: string
          payload?: NonNullable<Json>
          recipient?: string | null
          recipient_user?: string | null
          status?: string
          template?: string
        }
        Relationships: []
      }
      notifications: {
        Row: {
          body: string | null
          created_at: string
          id: string
          link: string | null
          read: boolean
          title: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          body?: string | null
          created_at?: string
          id?: string
          link?: string | null
          read?: boolean
          title: string
          user_id: string
        }
        Update: {
          body?: string | null
          created_at?: string
          id?: string
          link?: string | null
          read?: boolean
          title?: string
          user_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "notifications_user_id_fkey"
            columns: ["user_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      profiles: {
        Row: {
          cost_rate_per_hour: number
          created_at: string | null
          date_of_joining: string | null
          date_of_leaving: string | null
          designation: string | null
          email: string | null
          emp_code: string | null
          full_name: string
          id: string
          is_demo: boolean
          is_team_head: boolean
          level: string | null
          monthly_cost: number
          phone: string | null
          skills: NonNullable<Json>
          status: string
          team_id: string | null
          updated_at: string | null
          updated_by: string | null
        }
        ComputedFields: never
        Insert: {
          cost_rate_per_hour?: number
          created_at?: string | null
          date_of_joining?: string | null
          date_of_leaving?: string | null
          designation?: string | null
          email?: string | null
          emp_code?: string | null
          full_name?: string
          id: string
          is_demo?: boolean
          is_team_head?: boolean
          level?: string | null
          monthly_cost?: number
          phone?: string | null
          skills?: NonNullable<Json>
          status?: string
          team_id?: string | null
          updated_at?: string | null
          updated_by?: string | null
        }
        Update: {
          cost_rate_per_hour?: number
          created_at?: string | null
          date_of_joining?: string | null
          date_of_leaving?: string | null
          designation?: string | null
          email?: string | null
          emp_code?: string | null
          full_name?: string
          id?: string
          is_demo?: boolean
          is_team_head?: boolean
          level?: string | null
          monthly_cost?: number
          phone?: string | null
          skills?: NonNullable<Json>
          status?: string
          team_id?: string | null
          updated_at?: string | null
          updated_by?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "profiles_team_id_fkey"
            columns: ["team_id"]
            isOneToOne: false
            referencedRelation: "teams"
            referencedColumns: ["id"]
          },
        ]
      }
      settings: {
        Row: {
          key: string
          updated_at: string | null
          value: NonNullable<Json>
        }
        ComputedFields: never
        Insert: {
          key: string
          updated_at?: string | null
          value: NonNullable<Json>
        }
        Update: {
          key?: string
          updated_at?: string | null
          value?: NonNullable<Json>
        }
        Relationships: []
      }
      task_checklist: {
        Row: {
          done: boolean
          id: string
          label: string
          position: number
          task_id: string
        }
        ComputedFields: never
        Insert: {
          done?: boolean
          id?: string
          label: string
          position?: number
          task_id: string
        }
        Update: {
          done?: boolean
          id?: string
          label?: string
          position?: number
          task_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "task_checklist_task_id_fkey"
            columns: ["task_id"]
            isOneToOne: false
            referencedRelation: "tasks"
            referencedColumns: ["id"]
          },
        ]
      }
      task_comments: {
        Row: {
          author_id: string
          body: string
          created_at: string
          id: string
          task_id: string
        }
        ComputedFields: never
        Insert: {
          author_id?: string
          body: string
          created_at?: string
          id?: string
          task_id: string
        }
        Update: {
          author_id?: string
          body?: string
          created_at?: string
          id?: string
          task_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "task_comments_task_id_fkey"
            columns: ["task_id"]
            isOneToOne: false
            referencedRelation: "tasks"
            referencedColumns: ["id"]
          },
        ]
      }
      task_status_history: {
        Row: {
          changed_at: string
          changed_by: string | null
          from_assignee: string | null
          from_status: Database["public"]["Enums"]["task_status"] | null
          id: string
          note: string | null
          task_id: string
          to_assignee: string | null
          to_status: Database["public"]["Enums"]["task_status"] | null
        }
        ComputedFields: never
        Insert: {
          changed_at?: string
          changed_by?: string | null
          from_assignee?: string | null
          from_status?: Database["public"]["Enums"]["task_status"] | null
          id?: string
          note?: string | null
          task_id: string
          to_assignee?: string | null
          to_status?: Database["public"]["Enums"]["task_status"] | null
        }
        Update: {
          changed_at?: string
          changed_by?: string | null
          from_assignee?: string | null
          from_status?: Database["public"]["Enums"]["task_status"] | null
          id?: string
          note?: string | null
          task_id?: string
          to_assignee?: string | null
          to_status?: Database["public"]["Enums"]["task_status"] | null
        }
        Relationships: [
          {
            foreignKeyName: "task_status_history_task_id_fkey"
            columns: ["task_id"]
            isOneToOne: false
            referencedRelation: "tasks"
            referencedColumns: ["id"]
          },
        ]
      }
      task_type_standards: {
        Row: {
          active: boolean
          code: string | null
          form: string | null
          frequency: string | null
          id: string
          name: string
          notes: string | null
          standard_hours: number
          task_type: string
          team_id: string | null
          updated_at: string | null
          updated_by: string | null
        }
        ComputedFields: never
        Insert: {
          active?: boolean
          code?: string | null
          form?: string | null
          frequency?: string | null
          id?: string
          name: string
          notes?: string | null
          standard_hours?: number
          task_type?: string
          team_id?: string | null
          updated_at?: string | null
          updated_by?: string | null
        }
        Update: {
          active?: boolean
          code?: string | null
          form?: string | null
          frequency?: string | null
          id?: string
          name?: string
          notes?: string | null
          standard_hours?: number
          task_type?: string
          team_id?: string | null
          updated_at?: string | null
          updated_by?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "task_type_standards_team_id_fkey"
            columns: ["team_id"]
            isOneToOne: false
            referencedRelation: "teams"
            referencedColumns: ["id"]
          },
        ]
      }
      tasks: {
        Row: {
          assignee_id: string | null
          client_id: string | null
          completed_at: string | null
          compliance_item_id: string | null
          created_at: string
          created_by: string | null
          fee: number
          first_submitted_at: string | null
          id: string
          internal_deadline: string | null
          is_demo: boolean
          period_label: string | null
          rework_count: number
          source: string
          standard_hours: number
          status: Database["public"]["Enums"]["task_status"]
          statutory_due_date: string | null
          task_type: string
          team_id: string | null
          title: string
        }
        ComputedFields: never
        Insert: {
          assignee_id?: string | null
          client_id?: string | null
          completed_at?: string | null
          compliance_item_id?: string | null
          created_at?: string
          created_by?: string | null
          fee?: number
          first_submitted_at?: string | null
          id?: string
          internal_deadline?: string | null
          is_demo?: boolean
          period_label?: string | null
          rework_count?: number
          source?: string
          standard_hours?: number
          status?: Database["public"]["Enums"]["task_status"]
          statutory_due_date?: string | null
          task_type?: string
          team_id?: string | null
          title: string
        }
        Update: {
          assignee_id?: string | null
          client_id?: string | null
          completed_at?: string | null
          compliance_item_id?: string | null
          created_at?: string
          created_by?: string | null
          fee?: number
          first_submitted_at?: string | null
          id?: string
          internal_deadline?: string | null
          is_demo?: boolean
          period_label?: string | null
          rework_count?: number
          source?: string
          standard_hours?: number
          status?: Database["public"]["Enums"]["task_status"]
          statutory_due_date?: string | null
          task_type?: string
          team_id?: string | null
          title?: string
        }
        Relationships: [
          {
            foreignKeyName: "tasks_assignee_id_fkey"
            columns: ["assignee_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "tasks_client_id_fkey"
            columns: ["client_id"]
            isOneToOne: false
            referencedRelation: "clients"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "tasks_compliance_item_id_fkey"
            columns: ["compliance_item_id"]
            isOneToOne: false
            referencedRelation: "compliance_items"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "tasks_team_id_fkey"
            columns: ["team_id"]
            isOneToOne: false
            referencedRelation: "teams"
            referencedColumns: ["id"]
          },
        ]
      }
      teams: {
        Row: {
          code: string
          created_at: string | null
          id: string
          name: string
        }
        ComputedFields: never
        Insert: {
          code: string
          created_at?: string | null
          id?: string
          name: string
        }
        Update: {
          code?: string
          created_at?: string | null
          id?: string
          name?: string
        }
        Relationships: []
      }
      time_entries: {
        Row: {
          activity_match: number | null
          approved_by: string | null
          created_at: string | null
          ended_at: string | null
          id: string
          is_field: boolean
          is_manual: boolean
          is_paused: boolean
          minutes: number | null
          reason: string | null
          staff_id: string
          started_at: string
          status: string
          task_id: string | null
        }
        ComputedFields: never
        Insert: {
          activity_match?: number | null
          approved_by?: string | null
          created_at?: string | null
          ended_at?: string | null
          id?: string
          is_field?: boolean
          is_manual?: boolean
          is_paused?: boolean
          minutes?: never
          reason?: string | null
          staff_id?: string
          started_at?: string
          status?: string
          task_id?: string | null
        }
        Update: {
          activity_match?: number | null
          approved_by?: string | null
          created_at?: string | null
          ended_at?: string | null
          id?: string
          is_field?: boolean
          is_manual?: boolean
          is_paused?: boolean
          minutes?: never
          reason?: string | null
          staff_id?: string
          started_at?: string
          status?: string
          task_id?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "time_entries_staff_id_fkey"
            columns: ["staff_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "time_entries_task_id_fkey"
            columns: ["task_id"]
            isOneToOne: false
            referencedRelation: "tasks"
            referencedColumns: ["id"]
          },
        ]
      }
      user_roles: {
        Row: {
          id: string
          role: Database["public"]["Enums"]["app_role"]
          user_id: string
        }
        ComputedFields: never
        Insert: {
          id?: string
          role: Database["public"]["Enums"]["app_role"]
          user_id: string
        }
        Update: {
          id?: string
          role?: Database["public"]["Enums"]["app_role"]
          user_id?: string
        }
        Relationships: []
      }
    }
    Views: {
      [_ in never]: never
    }
    Functions: {
      _demo_live_activity: {
        Args: Record<PropertyKey, never>
        Returns: undefined
      }
      assignment_pnl: {
        Args: { _month: string }
        Returns: {
          approved_hours: number
          client_id: string
          client_name: string
          compliance_item_id: string
          cost: number
          fee: number
          status: Database["public"]["Enums"]["task_status"]
          statutory_due_date: string
          task_id: string
          team_id: string
          title: string
          total_cost: number
          total_hours: number
        }[]
      }
      can_manage_staff: { Args: { _staff: string }; Returns: boolean }
      can_see_staff: { Args: { _staff: string }; Returns: boolean }
      can_see_team: { Args: { _team: string }; Returns: boolean }
      categorize_activity: {
        Args: { _app: string; _domain: string }
        Returns: string
      }
      client_size: { Args: { _turnover: number }; Returns: string }
      current_team: { Args: Record<PropertyKey, never>; Returns: string }
      demo_refresh_live: {
        Args: Record<PropertyKey, never>
        Returns: undefined
      }
      engine_insert: {
        Args: { _ci: string; _due: string; _label: string }
        Returns: number
      }
      generate_monthly_tasks: { Args: { _month: string }; Returns: number }
      has_role: {
        Args: {
          _role: Database["public"]["Enums"]["app_role"]
          _user_id: string
        }
        Returns: boolean
      }
      ingest_activity: {
        Args: { _device: string; _events: Json }
        Returns: number
      }
      is_head: { Args: Record<PropertyKey, never>; Returns: boolean }
      is_partner: { Args: Record<PropertyKey, never>; Returns: boolean }
      my_roles: {
        Args: Record<PropertyKey, never>
        Returns: Database["public"]["Enums"]["app_role"][]
      }
      notify: {
        Args: { _body: string; _link: string; _title: string; _user: string }
        Returns: undefined
      }
      prev_working_day: { Args: { d: string }; Returns: string }
      recompute_activity_daily: {
        Args: { _date: string; _staff: string }
        Returns: undefined
      }
      recompute_activity_match: {
        Args: { _hi: string; _lo: string; _staff: string }
        Returns: undefined
      }
      reset_demo_data: { Args: Record<PropertyKey, never>; Returns: string }
      scorecard: {
        Args: { _month: string }
        Returns: {
          band: string
          designation: string
          efficiency: number
          full_name: string
          on_time: number
          productive: number
          quality: number
          rated: number
          rating: number
          staff_id: string
          team_id: string
          total: number
        }[]
      }
      seed_demo_data: { Args: Record<PropertyKey, never>; Returns: string }
      set_staff_skills: {
        Args: { _skills: Json; _staff: string }
        Returns: undefined
      }
      staff_directory: {
        Args: Record<PropertyKey, never>
        Returns: {
          designation: string
          full_name: string
          id: string
          is_team_head: boolean
          level: string
          team_id: string
        }[]
      }
      suggest_assignees: {
        Args: { _task: string }
        Returns: {
          availability: number
          designation: string
          familiarity: number
          full_name: string
          reason: string
          score: number
          skill: number
          spare_hours: number
          staff_id: string
        }[]
      }
      team_free_this_week: {
        Args: { _team: string }
        Returns: {
          free_hours: number
          full_name: string
          staff_id: string
        }[]
      }
      working_hours: { Args: Record<PropertyKey, never>; Returns: number }
    }
    Enums: {
      app_role: "partner" | "team_head" | "staff"
      task_status:
        | "created"
        | "in_queue"
        | "allocated"
        | "in_progress"
        | "review"
        | "rework"
        | "done"
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R
      }
      ? R
      : never
    : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I
      }
      ? I
      : never
    : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U
      }
      ? U
      : never
    : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends (DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never) = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends (PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never) = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never

export const Constants = {
  public: {
    Enums: {
      app_role: ["partner", "team_head", "staff"],
      task_status: [
        "created",
        "in_queue",
        "allocated",
        "in_progress",
        "review",
        "rework",
        "done",
      ],
    },
  },
} as const
