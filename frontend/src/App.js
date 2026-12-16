import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "@/context/AuthContext";
import ProtectedRoute from "@/components/ProtectedRoute";
import PublicLayout from "@/components/layout/PublicLayout";
import AdminLayout from "@/components/layout/AdminLayout";
import Home from "@/pages/public/Home";
import PropertyList from "@/pages/public/PropertyList";
import PropertyDetail from "@/pages/public/PropertyDetail";
import PropertiesSearch from "@/pages/public/PropertiesSearch";
import ListingDetail from "@/pages/public/ListingDetail";
import ManageListings from "@/pages/admin/ManageListings";
import ListingForm from "@/pages/admin/ListingForm";
import DataCentre from "@/pages/admin/DataCentre";
import Goals from "@/pages/admin/Goals";
import About from "@/pages/public/About";
import Contact from "@/pages/public/Contact";
import EnquiryPage from "@/pages/public/Enquiry";
import Login from "@/pages/admin/Login";
import Dashboard from "@/pages/admin/Dashboard";
import AdminProperties from "@/pages/admin/Properties";
import Leads from "@/pages/admin/Leads";
import Customers from "@/pages/admin/Customers";
import Staff from "@/pages/admin/Staff";
import AdminReports from "@/pages/admin/Reports";
import AdminCalendar from "@/pages/admin/Calendar";
import AdminLegal from "@/pages/admin/Legal";
import AdminRetention from "@/pages/admin/Retention";
import AdminLeadResponse from "@/pages/admin/LeadResponse";
import AdminPermissions from "@/pages/admin/Permissions";
import WhatsAppTemplates from "@/pages/admin/WhatsAppTemplates";
import AdminUsers from "@/pages/admin/Users";
import AdminTrash from "@/pages/admin/Trash";
import AdminTasks from "@/pages/admin/TaskTracker";
import TeamChat from "@/pages/admin/TeamChat";
import LocationTracking from "@/pages/admin/LocationTracking";
import CommReports from "@/pages/admin/CommReports";
import VoicePermissions from "@/pages/admin/VoicePermissions";
import Habits from "@/pages/admin/Habits";
import AiControlCenter from "@/pages/admin/AiControlCenter";
import MetaAds from "@/pages/admin/MetaAds";
import AdminMeetings from "@/pages/admin/Meetings";
import AdminNotes from "@/pages/admin/Notes";
import AdminLeadDetail from "@/pages/admin/LeadDetail";
import AdminFollowUps from "@/pages/admin/FollowUps";
import AdminSiteVisits from "@/pages/admin/SiteVisits";
import AdminAttendance from "@/pages/admin/Attendance";
import AdminLeaves from "@/pages/admin/Leaves";
import Settings from "@/pages/admin/Settings";
import AdminBills from "@/pages/admin/Bills";
import AdminBillForm from "@/pages/admin/BillForm";
import BillDetail from "@/pages/admin/BillDetail";
import CompanyBank from "@/pages/admin/CompanyBank";
import AdminWebsite from "@/pages/admin/Website";

export default function App() {
  return (
    <div className="App">
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<PublicLayout />}>
              <Route path="/" element={<Home />} />
              <Route path="/buy" element={<PropertyList defaultListing="sale" title="Buy" subtitle="Homes worth calling your own." />} />
              <Route path="/rent" element={<PropertyList defaultListing="rent" title="Rent" subtitle="Handpicked homes for every chapter." />} />
              <Route path="/commercial" element={<PropertyList defaultListing="lease" title="Commercial" subtitle="Grade-A offices, retail & warehousing." />} />
              <Route path="/property/:id" element={<PropertyDetail />} />
              <Route path="/properties" element={<PropertiesSearch />} />
              <Route path="/properties/:id" element={<ListingDetail />} />
              <Route path="/about" element={<About />} />
              <Route path="/enquiry" element={<EnquiryPage />} />
              <Route path="/contact" element={<Contact />} />
            </Route>

            <Route path="/admin/login" element={<Login />} />
            <Route path="/admin" element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}>
              <Route index element={<Dashboard />} />
              <Route path="properties" element={<AdminProperties />} />
              <Route path="listings" element={<ManageListings />} />
              <Route path="data" element={<DataCentre />} />
              <Route path="goals" element={<Goals />} />
              <Route path="listings/new" element={<ListingForm />} />
              <Route path="listings/:id/edit" element={<ListingForm />} />
              <Route path="leads" element={<Leads />} />
              <Route path="leads/:id" element={<AdminLeadDetail />} />
              <Route path="follow-ups" element={<AdminFollowUps />} />
              <Route path="site-visits" element={<AdminSiteVisits />} />
              <Route path="attendance" element={<AdminAttendance />} />
              <Route path="leaves" element={<AdminLeaves />} />
              <Route path="customers" element={<Customers />} />
              <Route path="staff" element={<Staff />} />
              <Route path="reports" element={<AdminReports />} />
              <Route path="calendar" element={<AdminCalendar />} />
              <Route path="tasks" element={<AdminTasks />} />
              <Route path="chat" element={<TeamChat />} />
              <Route path="locations" element={<LocationTracking />} />
              <Route path="comm-reports" element={<CommReports />} />
              <Route path="voice-permissions" element={<VoicePermissions />} />
              <Route path="habits" element={<Habits />} />
              <Route path="ai" element={<AiControlCenter />} />
              <Route path="ads" element={<MetaAds />} />
              <Route path="todos" element={<Navigate to="/admin/tasks" replace />} />
              <Route path="meetings" element={<AdminMeetings />} />
              <Route path="notes" element={<AdminNotes />} />
              <Route path="legal" element={<AdminLegal />} />
              <Route path="retention" element={<AdminRetention />} />
              <Route path="lead-response" element={<AdminLeadResponse />} />
              <Route path="bills" element={<AdminBills />} />
              <Route path="bills/new" element={<AdminBillForm />} />
              <Route path="bills/:id" element={<BillDetail />} />
              <Route path="bills/:id/edit" element={<AdminBillForm />} />
              <Route path="company-bank" element={<CompanyBank />} />
              <Route path="website" element={<AdminWebsite />} />
              <Route path="permissions" element={<AdminPermissions />} />
              <Route path="whatsapp-templates" element={<WhatsAppTemplates />} />
              <Route path="users" element={<AdminUsers />} />
              <Route path="trash" element={<AdminTrash />} />
              <Route path="settings" element={<Settings />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </div>
  );
}
