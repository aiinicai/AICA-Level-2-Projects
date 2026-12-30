// DEMO ONLY: fictional guests and wedding content. Contains no real data.
// @ts-nocheck

const G=(id,known,official,family,room,type,stays)=>({id,known_name:known,official_name:official,family,room,room_type:type,stays});
const ST=(r,a,b)=>[19,20,21,22].map(n=>n>=a&&n<=b?r:"");
const guests=[
G("g1","Anita","Anita Nair","Nair","205","Deluxe",ST("205",19,22)),
G("g2","Rohan","Rohan Nair","Nair","205","Deluxe",ST("205",19,22)),
G("g3","Meera","Meera Nair","Nair","205","Deluxe",ST("205",19,22)),
G("g4","Arun","Arun Menon","Menon","214","Deluxe",ST("214",20,22)),
G("g5","Latha","Latha Menon","Menon","214","Deluxe",ST("214",20,22)),
G("g6","Daniel","Daniel Fernandes","Fernandes","208","Deluxe",ST("208",19,21)),
G("g7","Grace","Grace Fernandes","Fernandes","208","Deluxe",ST("208",19,21)),
G("g8","Thomas","Thomas Kurian","Kurian","211","Pool Cottage",ST("211",19,22)),
G("g9","Susan","Susan Kurian","Kurian","211","Pool Cottage",ST("211",19,22)),
G("g10","Joseph","Joseph Mathew","Mathew","203","Deluxe",ST("203",20,22)),
G("g11","Betty","Betty Mathew","Mathew","203","Deluxe",ST("203",20,22)),
G("g12","Nikhil","Nikhil Pillai","Pillai","","",["","","",""]),
];
const E=(id,day,s,e,title,place,notes,pl=null)=>({id,day,start_time:s,end_time:e,title,place,notes,map_url:"",map_place_id:pl});
const events=[
E("e1","2026-12-19","15:00","18:00","Check-in and welcome drinks","Nihari Resort and Spa","Rooms are ready from 2 pm. Welcome drinks on the lawn.","p-lawn"),
E("e2","2026-12-19","19:30","22:00","Welcome dinner","Dining hall","Relaxed dress. Kerala and continental buffet.","p-dining"),
E("e3","2026-12-20","10:00","12:30","Haldi","Lawn","Wear yellow if you have it.","p-lawn"),
E("e4","2026-12-20","16:00","18:00","Mehendi and music","Pool deck","Songs and snacks by the pool.","p-pool"),
E("e5","2026-12-20","19:30","22:30","Sangeet night","Chakolas Pavilion","Performances by both families.","p-pavilion"),
E("e6","2026-12-21","09:15","","Buses leave for the wedding","Resort lobby","Be at the lobby by 9:00 am.",null),
E("e7","2026-12-21","10:30","12:30","Wedding","Wedding venue","Seating on arrival. Phones on silent please.",null),
E("e8","2026-12-21","13:00","15:00","Wedding lunch","Chakolas Pavilion","Veg and non-veg counters.","p-pavilion"),
E("e9","2026-12-21","18:30","22:30","Elimullil family get-together","Chakolas Pavilion","Dinner and family time.","p-pavilion"),
E("e10","2026-12-22","08:00","10:30","Farewell breakfast","Dining hall","Check-out by 12 noon.","p-dining"),
];
const A=(id,title,body,at)=>({id,title,body,created_at:at,image_url:null});
const announcements=[
A("a1","Buses to the wedding","Buses leave the resort at **9:15 am** on the 21st.\n\n- Be in the lobby by {gold|9:00 am}\n- Carry your *invitation* and a light shawl\n- Elderly guests may board first\n\nQuestions? Message the [helpdesk](https://example.com).","2026-12-11T08:00:00Z"),
A("a2","Welcome to Nihari","We are so happy you are here. Check the Events page for the plan, and message the helpdesk if you need anything.","2026-12-13T09:30:00Z"),
];
const C=(name,dishes)=>({name,dishes:dishes.map(([n,v])=>({name:n,veg:v}))});
const meals=[
{id:"m1",tab:"Wedding day",title:"Wedding lunch",time_text:"1:00 pm",place:"Chakolas Pavilion",note:"Jain and vegetarian counters available.",courses:[C("Starters",[["Paneer tikka",true],["Chicken 65",false]]),C("Main course",[["Vegetable stew with appam",true],["Kerala fish curry",false],["Malabar biryani",false]]),C("Dessert",[["Payasam",true],["Ice cream",true]])],file_url:null,file_name:null},
{id:"m2",tab:"Welcome dinner",title:"Welcome dinner",time_text:"7:30 pm",place:"Dining hall",note:"Tell us about any allergies and we will pass it on.",courses:[C("Mains",[["Appam and vegetable stew",true],["Chicken roast",false]]),C("Dessert",[["Elaneer payasam",true]])],file_url:null,file_name:null},
];
const info=[
{id:"i1",title:"Important contacts",kind:"contacts",body:"",items:[{label:"Wedding helpdesk",value:"+91 90000 00000"},{label:"Resort reception",value:"+91 90000 11111"}]},
{id:"i2",title:"Good to know",kind:"faq",body:"",items:[{label:"What should I wear to the wedding?",value:"Festive Indian or semi-formal. Light colours work well in the heat."},{label:"Is there parking?",value:"Yes, at the resort and at the pavilion."}]},
{id:"i3",title:"Packing list",kind:"list",body:"",items:[{label:"Light clothes",value:""},{label:"Comfortable footwear",value:""},{label:"Swimwear for the pool",value:""}]},
];
const places=[{key:"resort",name:"Nihari Resort and Spa",address:"Kadamakudy, Kochi",maps_url:""},{key:"venue",name:"To be announced",address:"",maps_url:""}];
const P=(room,x,y)=>({room,x,y,rotation:0});
const positions=[P("203",74,52),P("204",70,44),P("205",62,59),P("206",58,50),P("207",52,40),P("208",44,30),P("209",34,38),P("210",24,28),P("211",40,66),P("214",80,72)];
const M=(id,label,note,x,y)=>({id,label,note,x,y,rotation:0});
const mapPlaces=[M("p-lawn","Lawn","Welcome drinks and haldi",55,76),M("p-dining","Dining hall","Meals",72,86),M("p-pavilion","Chakolas Pavilion","Wedding lunch and sangeet",30,52),M("p-pool","Pool deck","Mehendi",48,24),M("p-spa","Spa","Treatments",86,38)];
const resources=[
{id:"r1",section:"programme",title:"Order of service",body:"**Wedding ceremony**, 21 December\n\n1. Processional\n2. Welcome and prayer\n3. {gold|Exchange of vows}\n4. Blessing by the elders\n5. Recessional",event_id:"e7",file_name:null,file_url:null},
{id:"r2",section:"songs",title:"Hymn: Amazing Grace",body:"{serif|Amazing grace, how sweet the sound}\n*That saved a wretch like me*\n\n- Sung together in the second verse",event_id:"e7",file_name:null,file_url:null},
{id:"r3",section:"readings",title:"Reading: 1 Corinthians 13",body:"{large|Love is patient, love is kind.}\n\nRead by Susan Kurian.",event_id:null,file_name:null,file_url:null},
];
const spa={intro:"A quiet corner of the resort for **massages**, facials and {green|ayurvedic therapies}. Booking ahead is *strongly advised* on wedding weekend.",location:"Next to the pool deck. Follow the path past the lawn.",hours:"Daily, 9:00 am to 7:00 pm\nLast booking at 6:00 pm",contact_name:"Spa reception",contact_phone:"+91 90000 22222",contact_whatsapp:"+91 90000 22222",facilities:[{name:"Abhyanga massage",details:"60 minutes of warm herbal oil massage.",price:"From Rs 3,500"},{name:"Aromatherapy facial",details:"45 minutes, suited to all skin types.",price:"From Rs 2,800"},{name:"Foot reflexology",details:"30 minutes, perfect after a long day of events.",price:"From Rs 1,500"},{name:"Couples retreat",details:"Two massages in a private room, with tea.",price:"From Rs 7,000"}],file_name:"",file_url:null};
const bundle={fetchedAt:"2026-12-13T15:00:00Z",guests,events,announcements,meals,resources,info,places,positions,mapPlaces,spa,settings:{whatsapp_group_link:"",parking_notes:"Parking is available at the resort and at the pavilion.",allergy_note:"Tell us about any allergies and we will pass it on."},transport:{signup:null,messages:[]}};

export const demoBundle = bundle;
export const DEMO_CODE = "DEMO";
export const DEMO_TOKEN = "demo-device-pass-000000000000000000000000000000";
