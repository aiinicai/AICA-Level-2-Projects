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
      bookings: {
        Row: {
          admin_notified_at: string | null
          amount: number
          approval_webhook_sent_at: string | null
          calendar_event_id: string | null
          created_at: string
          date: string
          duration_minutes: number
          email: string
          id: string
          meet_link: string | null
          name: string
          payment_ref: string | null
          phone: string
          reject_reason: string | null
          start_time: string
          state: string | null
          status: Database["public"]["Enums"]["booking_status"]
          user_id: string | null
        }
        ComputedFields: never
        Insert: {
          admin_notified_at?: string | null
          amount: number
          approval_webhook_sent_at?: string | null
          calendar_event_id?: string | null
          created_at?: string
          date: string
          duration_minutes: number
          email: string
          id?: string
          meet_link?: string | null
          name: string
          payment_ref?: string | null
          phone: string
          reject_reason?: string | null
          start_time: string
          state?: string | null
          status?: Database["public"]["Enums"]["booking_status"]
          user_id?: string | null
        }
        Update: {
          admin_notified_at?: string | null
          amount?: number
          approval_webhook_sent_at?: string | null
          calendar_event_id?: string | null
          created_at?: string
          date?: string
          duration_minutes?: number
          email?: string
          id?: string
          meet_link?: string | null
          name?: string
          payment_ref?: string | null
          phone?: string
          reject_reason?: string | null
          start_time?: string
          state?: string | null
          status?: Database["public"]["Enums"]["booking_status"]
          user_id?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "bookings_user_id_fkey"
            columns: ["user_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      calendar_oauth_states: {
        Row: {
          created_at: string
          expires_at: string
          state: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          expires_at: string
          state?: string
          user_id: string
        }
        Update: {
          created_at?: string
          expires_at?: string
          state?: string
          user_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "calendar_oauth_states_user_id_fkey"
            columns: ["user_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      google_calendar_tokens: {
        Row: {
          account_email: string | null
          id: number
          refresh_token: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          account_email?: string | null
          id?: number
          refresh_token: string
          updated_at?: string
        }
        Update: {
          account_email?: string | null
          id?: number
          refresh_token?: string
          updated_at?: string
        }
        Relationships: []
      }
      mcq_attempts: {
        Row: {
          attempt_no: number
          chapter: string
          course: string
          id: string
          score: number
          subject: string
          submitted_at: string
          time_taken_seconds: number
          total: number
          user_id: string | null
        }
        ComputedFields: never
        Insert: {
          attempt_no: number
          chapter: string
          course: string
          id: string
          score: number
          subject: string
          submitted_at?: string
          time_taken_seconds?: number
          total: number
          user_id?: string | null
        }
        Update: {
          attempt_no?: number
          chapter?: string
          course?: string
          id?: string
          score?: number
          subject?: string
          submitted_at?: string
          time_taken_seconds?: number
          total?: number
          user_id?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "mcq_attempts_id_fkey"
            columns: ["id"]
            isOneToOne: true
            referencedRelation: "quiz_attempts"
            referencedColumns: ["id"]
          },
        ]
      }
      mcq_purchases: {
        Row: {
          access_until: string | null
          amount: number
          course: string
          created_at: string
          id: string
          payment_ref: string
          status: Database["public"]["Enums"]["purchase_status"]
          upi_reference: string | null
          user_email: string | null
          user_id: string
          user_name: string | null
        }
        ComputedFields: never
        Insert: {
          access_until?: string | null
          amount?: number
          course: string
          created_at?: string
          id?: string
          payment_ref: string
          status?: Database["public"]["Enums"]["purchase_status"]
          upi_reference?: string | null
          user_email?: string | null
          user_id: string
          user_name?: string | null
        }
        Update: {
          access_until?: string | null
          amount?: number
          course?: string
          created_at?: string
          id?: string
          payment_ref?: string
          status?: Database["public"]["Enums"]["purchase_status"]
          upi_reference?: string | null
          user_email?: string | null
          user_id?: string
          user_name?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "mcq_purchases_user_id_fkey"
            columns: ["user_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      mcqs: {
        Row: {
          chapter: string
          correct_option: string
          course: string
          created_at: string
          explanation: string
          id: string
          option_a: string
          option_b: string
          option_c: string
          option_d: string
          question: string
          subject: string
        }
        ComputedFields: never
        Insert: {
          chapter: string
          correct_option: string
          course: string
          created_at?: string
          explanation: string
          id?: string
          option_a: string
          option_b: string
          option_c: string
          option_d: string
          question: string
          subject: string
        }
        Update: {
          chapter?: string
          correct_option?: string
          course?: string
          created_at?: string
          explanation?: string
          id?: string
          option_a?: string
          option_b?: string
          option_c?: string
          option_d?: string
          question?: string
          subject?: string
        }
        Relationships: []
      }
      profiles: {
        Row: {
          created_at: string
          email: string
          full_name: string | null
          id: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          email: string
          full_name?: string | null
          id: string
        }
        Update: {
          created_at?: string
          email?: string
          full_name?: string | null
          id?: string
        }
        Relationships: []
      }
      quiz_attempts: {
        Row: {
          chapter: string
          course: string
          created_at: string
          guest_token: string | null
          id: string
          is_paid: boolean
          question_ids: string[]
          question_snapshot: Json | null
          result_data: Json | null
          result_notified_at: string | null
          result_payload: Json | null
          student_email: string | null
          student_name: string | null
          subject: string
          submitted_at: string | null
          user_id: string | null
        }
        ComputedFields: never
        Insert: {
          chapter: string
          course: string
          created_at?: string
          guest_token?: string | null
          id?: string
          is_paid?: boolean
          question_ids: string[]
          question_snapshot?: Json | null
          result_data?: Json | null
          result_notified_at?: string | null
          result_payload?: Json | null
          student_email?: string | null
          student_name?: string | null
          subject: string
          submitted_at?: string | null
          user_id?: string | null
        }
        Update: {
          chapter?: string
          course?: string
          created_at?: string
          guest_token?: string | null
          id?: string
          is_paid?: boolean
          question_ids?: string[]
          question_snapshot?: Json | null
          result_data?: Json | null
          result_notified_at?: string | null
          result_payload?: Json | null
          student_email?: string | null
          student_name?: string | null
          subject?: string
          submitted_at?: string | null
          user_id?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "quiz_attempts_user_id_fkey"
            columns: ["user_id"]
            isOneToOne: false
            referencedRelation: "profiles"
            referencedColumns: ["id"]
          },
        ]
      }
      subscribers: {
        Row: {
          created_at: string
          email: string
          id: string
          name: string
          phone: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          email: string
          id?: string
          name: string
          phone: string
        }
        Update: {
          created_at?: string
          email?: string
          id?: string
          name?: string
          phone?: string
        }
        Relationships: []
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
      create_booking: {
        Args: {
          p_date: string
          p_duration_minutes: number
          p_email: string
          p_name: string
          p_payment_ref?: string
          p_phone: string
          p_start_time: string
        }
        Returns: {
          admin_notified_at: string | null
          amount: number
          approval_webhook_sent_at: string | null
          calendar_event_id: string | null
          created_at: string
          date: string
          duration_minutes: number
          email: string
          id: string
          meet_link: string | null
          name: string
          payment_ref: string | null
          phone: string
          reject_reason: string | null
          start_time: string
          state: string | null
          status: Database["public"]["Enums"]["booking_status"]
          user_id: string | null
        }
        SetofOptions: {
          from: "*"
          to: "bookings"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      create_booking_with_state: {
        Args: {
          p_date: string
          p_duration_minutes: number
          p_email: string
          p_name: string
          p_payment_ref?: string
          p_phone: string
          p_start_time: string
          p_state: string
        }
        Returns: {
          admin_notified_at: string | null
          amount: number
          approval_webhook_sent_at: string | null
          calendar_event_id: string | null
          created_at: string
          date: string
          duration_minutes: number
          email: string
          id: string
          meet_link: string | null
          name: string
          payment_ref: string | null
          phone: string
          reject_reason: string | null
          start_time: string
          state: string | null
          status: Database["public"]["Enums"]["booking_status"]
          user_id: string | null
        }
        SetofOptions: {
          from: "*"
          to: "bookings"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      get_booked_slots: {
        Args: { p_from: string; p_to: string }
        Returns: {
          booking_date: string
          duration_minutes: number
          start_time: string
        }[]
      }
      has_role: {
        Args: {
          _role: Database["public"]["Enums"]["app_role"]
          _user_id: string
        }
        Returns: boolean
      }
      record_mcq_submission: {
        Args: {
          p_attempt_id: string
          p_payload: Json
          p_result: Json
          p_score: number
          p_time: number
          p_total: number
        }
        Returns: {
          attempt_no: number
          chapter: string
          course: string
          id: string
          score: number
          subject: string
          submitted_at: string
          time_taken_seconds: number
          total: number
          user_id: string | null
        }
        SetofOptions: {
          from: "*"
          to: "mcq_attempts"
          isOneToOne: true
          isSetofReturn: false
        }
      }
    }
    Enums: {
      app_role: "admin" | "user"
      booking_status: "pending" | "approved" | "rejected"
      purchase_status: "active" | "revoked" | "pending" | "expired"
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
      app_role: ["admin", "user"],
      booking_status: ["pending", "approved", "rejected"],
      purchase_status: ["active", "revoked", "pending", "expired"],
    },
  },
} as const
