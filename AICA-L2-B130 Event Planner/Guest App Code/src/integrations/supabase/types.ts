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
      announcements: {
        Row: {
          audience: string
          body: string
          created_at: string
          id: string
          image_path: string | null
          is_sample: boolean
          title: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          audience?: string
          body: string
          created_at?: string
          id?: string
          image_path?: string | null
          is_sample?: boolean
          title?: string
          updated_at?: string
        }
        Update: {
          audience?: string
          body?: string
          created_at?: string
          id?: string
          image_path?: string | null
          is_sample?: boolean
          title?: string
          updated_at?: string
        }
        Relationships: []
      }
      contributors: {
        Row: {
          access_code: string
          created_at: string
          family: string
          guest_name: string
          id: string
        }
        ComputedFields: never
        Insert: {
          access_code: string
          created_at?: string
          family?: string
          guest_name: string
          id?: string
        }
        Update: {
          access_code?: string
          created_at?: string
          family?: string
          guest_name?: string
          id?: string
        }
        Relationships: []
      }
      events: {
        Row: {
          created_at: string
          day: string
          end_time: string
          id: string
          is_sample: boolean
          map_place_id: string | null
          map_url: string
          notes: string
          place: string
          start_time: string
          title: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          day: string
          end_time?: string
          id?: string
          is_sample?: boolean
          map_place_id?: string | null
          map_url?: string
          notes?: string
          place?: string
          start_time?: string
          title: string
        }
        Update: {
          created_at?: string
          day?: string
          end_time?: string
          id?: string
          is_sample?: boolean
          map_place_id?: string | null
          map_url?: string
          notes?: string
          place?: string
          start_time?: string
          title?: string
        }
        Relationships: [
          {
            foreignKeyName: "events_map_place_id_fkey"
            columns: ["map_place_id"]
            isOneToOne: false
            referencedRelation: "map_places"
            referencedColumns: ["id"]
          },
        ]
      }
      families: {
        Row: {
          access_code: string
          created_at: string
          id: string
          name: string
          payment_note: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          access_code: string
          created_at?: string
          id?: string
          name: string
          payment_note?: string
          updated_at?: string
        }
        Update: {
          access_code?: string
          created_at?: string
          id?: string
          name?: string
          payment_note?: string
          updated_at?: string
        }
        Relationships: []
      }
      family_adjustments: {
        Row: {
          amount: number
          created_at: string
          family_id: string
          id: string
          kind: string
          note: string
        }
        ComputedFields: never
        Insert: {
          amount: number
          created_at?: string
          family_id: string
          id?: string
          kind: string
          note?: string
        }
        Update: {
          amount?: number
          created_at?: string
          family_id?: string
          id?: string
          kind?: string
          note?: string
        }
        Relationships: [
          {
            foreignKeyName: "family_adjustments_family_id_fkey"
            columns: ["family_id"]
            isOneToOne: false
            referencedRelation: "families"
            referencedColumns: ["id"]
          },
        ]
      }
      family_invoices: {
        Row: {
          amount_due: number
          amount_received: number
          family_id: string
          file_name: string | null
          file_path: string | null
          id: string
          kind: string
          note: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          amount_due?: number
          amount_received?: number
          family_id: string
          file_name?: string | null
          file_path?: string | null
          id?: string
          kind: string
          note?: string
          updated_at?: string
        }
        Update: {
          amount_due?: number
          amount_received?: number
          family_id?: string
          file_name?: string | null
          file_path?: string | null
          id?: string
          kind?: string
          note?: string
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "family_invoices_family_id_fkey"
            columns: ["family_id"]
            isOneToOne: false
            referencedRelation: "families"
            referencedColumns: ["id"]
          },
        ]
      }
      feedback: {
        Row: {
          created_at: string
          id: string
          is_read: boolean
          message: string
          name: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          id?: string
          is_read?: boolean
          message: string
          name?: string
        }
        Update: {
          created_at?: string
          id?: string
          is_read?: boolean
          message?: string
          name?: string
        }
        Relationships: []
      }
      getting_there: {
        Row: {
          address: string
          is_sample: boolean
          key: string
          maps_url: string
          name: string
        }
        ComputedFields: never
        Insert: {
          address?: string
          is_sample?: boolean
          key: string
          maps_url?: string
          name?: string
        }
        Update: {
          address?: string
          is_sample?: boolean
          key?: string
          maps_url?: string
          name?: string
        }
        Relationships: []
      }
      guest_photos: {
        Row: {
          created_at: string
          guest_name: string
          height: number | null
          id: string
          path: string
          session_id: string | null
          thumb_path: string
          width: number | null
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          guest_name?: string
          height?: number | null
          id?: string
          path: string
          session_id?: string | null
          thumb_path: string
          width?: number | null
        }
        Update: {
          created_at?: string
          guest_name?: string
          height?: number | null
          id?: string
          path?: string
          session_id?: string | null
          thumb_path?: string
          width?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "guest_photos_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: false
            referencedRelation: "guest_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      guest_sessions: {
        Row: {
          code_fails: number
          code_locked_until: string | null
          contributor_id: string | null
          created_at: string
          family_id: string | null
          id: string
          picked_at: string | null
          picked_family: string
          picked_name: string
          token_hash: string
        }
        ComputedFields: never
        Insert: {
          code_fails?: number
          code_locked_until?: string | null
          contributor_id?: string | null
          created_at?: string
          family_id?: string | null
          id?: string
          picked_at?: string | null
          picked_family?: string
          picked_name?: string
          token_hash: string
        }
        Update: {
          code_fails?: number
          code_locked_until?: string | null
          contributor_id?: string | null
          created_at?: string
          family_id?: string | null
          id?: string
          picked_at?: string | null
          picked_family?: string
          picked_name?: string
          token_hash?: string
        }
        Relationships: [
          {
            foreignKeyName: "guest_sessions_contributor_id_fkey"
            columns: ["contributor_id"]
            isOneToOne: false
            referencedRelation: "contributors"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "guest_sessions_family_id_fkey"
            columns: ["family_id"]
            isOneToOne: false
            referencedRelation: "families"
            referencedColumns: ["id"]
          },
        ]
      }
      guests: {
        Row: {
          created_at: string
          family: string
          id: string
          is_sample: boolean
          known_name: string
          official_name: string
          room: string
          room_type: string
          stays: string[]
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          family?: string
          id?: string
          is_sample?: boolean
          known_name: string
          official_name?: string
          room?: string
          room_type?: string
          stays?: string[]
        }
        Update: {
          created_at?: string
          family?: string
          id?: string
          is_sample?: boolean
          known_name?: string
          official_name?: string
          room?: string
          room_type?: string
          stays?: string[]
        }
        Relationships: []
      }
      info_sections: {
        Row: {
          body: string
          created_at: string
          id: string
          is_sample: boolean
          items: NonNullable<Json>
          kind: string
          sort: number
          title: string
        }
        ComputedFields: never
        Insert: {
          body?: string
          created_at?: string
          id?: string
          is_sample?: boolean
          items?: NonNullable<Json>
          kind?: string
          sort?: number
          title: string
        }
        Update: {
          body?: string
          created_at?: string
          id?: string
          is_sample?: boolean
          items?: NonNullable<Json>
          kind?: string
          sort?: number
          title?: string
        }
        Relationships: []
      }
      map_places: {
        Row: {
          created_at: string
          id: string
          label: string
          note: string
          rotation: number
          x: number
          y: number
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          id?: string
          label: string
          note?: string
          rotation?: number
          x: number
          y: number
        }
        Update: {
          created_at?: string
          id?: string
          label?: string
          note?: string
          rotation?: number
          x?: number
          y?: number
        }
        Relationships: []
      }
      meals: {
        Row: {
          courses: NonNullable<Json>
          created_at: string
          file_name: string | null
          file_path: string | null
          id: string
          is_sample: boolean
          note: string
          place: string
          sort: number
          tab: string
          time_text: string
          title: string
        }
        ComputedFields: never
        Insert: {
          courses?: NonNullable<Json>
          created_at?: string
          file_name?: string | null
          file_path?: string | null
          id?: string
          is_sample?: boolean
          note?: string
          place?: string
          sort?: number
          tab: string
          time_text?: string
          title: string
        }
        Update: {
          courses?: NonNullable<Json>
          created_at?: string
          file_name?: string | null
          file_path?: string | null
          id?: string
          is_sample?: boolean
          note?: string
          place?: string
          sort?: number
          tab?: string
          time_text?: string
          title?: string
        }
        Relationships: []
      }
      messages: {
        Row: {
          body: string
          created_at: string
          family: string
          from_staff: boolean
          guest_name: string
          id: string
          read_by_guest: boolean
          read_by_staff: boolean
          sender_name: string
          session_id: string
        }
        ComputedFields: never
        Insert: {
          body: string
          created_at?: string
          family?: string
          from_staff?: boolean
          guest_name?: string
          id?: string
          read_by_guest?: boolean
          read_by_staff?: boolean
          sender_name?: string
          session_id: string
        }
        Update: {
          body?: string
          created_at?: string
          family?: string
          from_staff?: boolean
          guest_name?: string
          id?: string
          read_by_guest?: boolean
          read_by_staff?: boolean
          sender_name?: string
          session_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "messages_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: false
            referencedRelation: "guest_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      organiser_allowlist: {
        Row: {
          created_at: string
          email: string
          role: Database["public"]["Enums"]["app_role"]
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          email: string
          role?: Database["public"]["Enums"]["app_role"]
        }
        Update: {
          created_at?: string
          email?: string
          role?: Database["public"]["Enums"]["app_role"]
        }
        Relationships: []
      }
      push_subscriptions: {
        Row: {
          auth: string
          created_at: string
          endpoint: string
          id: string
          p256dh: string
          session_id: string
        }
        ComputedFields: never
        Insert: {
          auth: string
          created_at?: string
          endpoint: string
          id?: string
          p256dh: string
          session_id: string
        }
        Update: {
          auth?: string
          created_at?: string
          endpoint?: string
          id?: string
          p256dh?: string
          session_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "push_subscriptions_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: false
            referencedRelation: "guest_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      resources: {
        Row: {
          body: string
          created_at: string
          event_id: string | null
          file_name: string | null
          file_path: string | null
          id: string
          section: string
          sort: number
          title: string
          updated_at: string
          updated_by: string
        }
        ComputedFields: never
        Insert: {
          body?: string
          created_at?: string
          event_id?: string | null
          file_name?: string | null
          file_path?: string | null
          id?: string
          section: string
          sort?: number
          title: string
          updated_at?: string
          updated_by?: string
        }
        Update: {
          body?: string
          created_at?: string
          event_id?: string | null
          file_name?: string | null
          file_path?: string | null
          id?: string
          section?: string
          sort?: number
          title?: string
          updated_at?: string
          updated_by?: string
        }
        Relationships: [
          {
            foreignKeyName: "resources_event_id_fkey"
            columns: ["event_id"]
            isOneToOne: false
            referencedRelation: "events"
            referencedColumns: ["id"]
          },
        ]
      }
      room_positions: {
        Row: {
          is_sample: boolean
          room: string
          rotation: number
          x: number
          y: number
        }
        ComputedFields: never
        Insert: {
          is_sample?: boolean
          room: string
          rotation?: number
          x: number
          y: number
        }
        Update: {
          is_sample?: boolean
          room?: string
          rotation?: number
          x?: number
          y?: number
        }
        Relationships: []
      }
      settings: {
        Row: {
          allergy_note: string
          id: boolean
          parking_notes: string
          photos_link: string
          updated_at: string
          wedding_code: string
          whatsapp_group_link: string
        }
        ComputedFields: never
        Insert: {
          allergy_note?: string
          id?: boolean
          parking_notes?: string
          photos_link?: string
          updated_at?: string
          wedding_code?: string
          whatsapp_group_link?: string
        }
        Update: {
          allergy_note?: string
          id?: boolean
          parking_notes?: string
          photos_link?: string
          updated_at?: string
          wedding_code?: string
          whatsapp_group_link?: string
        }
        Relationships: []
      }
      spa: {
        Row: {
          contact_name: string
          contact_phone: string
          contact_whatsapp: string
          facilities: NonNullable<Json>
          file_name: string
          file_path: string
          hours: string
          id: boolean
          intro: string
          location: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          contact_name?: string
          contact_phone?: string
          contact_whatsapp?: string
          facilities?: NonNullable<Json>
          file_name?: string
          file_path?: string
          hours?: string
          id?: boolean
          intro?: string
          location?: string
          updated_at?: string
        }
        Update: {
          contact_name?: string
          contact_phone?: string
          contact_whatsapp?: string
          facilities?: NonNullable<Json>
          file_name?: string
          file_path?: string
          hours?: string
          id?: boolean
          intro?: string
          location?: string
          updated_at?: string
        }
        Relationships: []
      }
      staff_push_subscriptions: {
        Row: {
          auth: string
          created_at: string
          endpoint: string
          id: string
          p256dh: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          auth: string
          created_at?: string
          endpoint: string
          id?: string
          p256dh: string
          user_id: string
        }
        Update: {
          auth?: string
          created_at?: string
          endpoint?: string
          id?: string
          p256dh?: string
          user_id?: string
        }
        Relationships: []
      }
      transport_signups: {
        Row: {
          created_at: string
          guest_id: string | null
          id: string
          party_size: number
          session_id: string
          traveller_name: string
          updated_at: string
          whatsapp: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          guest_id?: string | null
          id?: string
          party_size?: number
          session_id: string
          traveller_name?: string
          updated_at?: string
          whatsapp: string
        }
        Update: {
          created_at?: string
          guest_id?: string | null
          id?: string
          party_size?: number
          session_id?: string
          traveller_name?: string
          updated_at?: string
          whatsapp?: string
        }
        Relationships: [
          {
            foreignKeyName: "transport_signups_guest_id_fkey"
            columns: ["guest_id"]
            isOneToOne: false
            referencedRelation: "guests"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "transport_signups_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: true
            referencedRelation: "guest_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      user_roles: {
        Row: {
          created_at: string
          email: string
          id: string
          role: Database["public"]["Enums"]["app_role"]
          user_id: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          email?: string
          id?: string
          role: Database["public"]["Enums"]["app_role"]
          user_id: string
        }
        Update: {
          created_at?: string
          email?: string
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
      can_post_updates: { Args: Record<PropertyKey, never>; Returns: boolean }
      claim_organiser_role: {
        Args: Record<PropertyKey, never>
        Returns: string
      }
      clear_sample_data: {
        Args: Record<PropertyKey, never>
        Returns: undefined
      }
      has_role: {
        Args: {
          _role: Database["public"]["Enums"]["app_role"]
          _user_id: string
        }
        Returns: boolean
      }
      is_organiser: { Args: Record<PropertyKey, never>; Returns: boolean }
      replace_guests: {
        Args: { _guests: Json; _positions?: Json }
        Returns: number
      }
    }
    Enums: {
      app_role: "admin" | "organiser" | "host"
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
      app_role: ["admin", "organiser", "host"],
    },
  },
} as const
