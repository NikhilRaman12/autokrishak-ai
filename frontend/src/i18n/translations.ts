import type { LanguageCode, NavTab, OrderStatus } from '../types';

export interface UiStrings {
  appName: string;
  appSubtitle: string;
  syntheticNotice: string;
  loginTitle: string;
  loginSubtitle: string;
  signIn: string;
  logout: string;
  languageLabel: string;
  stateLabel: string;
  dateLabel: string;
  searchPlaceholder: string;
  applyFilters: string;
  resetFilters: string;
  noData: string;
  loading: string;
  unauthorized: string;
  groups: {
    overview: string;
    operations: string;
    intelligence: string;
    aiPlatform: string;
    governance: string;
    system: string;
  };
  nav: Record<NavTab, string>;
  commandCentre: {
    title: string;
    subtitle: string;
    totalOrders: string;
    awaitingApproval: string;
    confirmedOrders: string;
    pendingFulfilment: string;
    inventoryAtRisk: string;
    stockOutProducts: string;
    activeRetailers: string;
    orderValue: string;
    orderTrend: string;
    statusDist: string;
    regionalPerf: string;
    inventoryRisk: string;
    cropDist: string;
    fulfilmentPerf: string;
    exceptionsTitle: string;
    recentOrdersTitle: string;
  };
  voice: {
    title: string;
    subtitle: string;
    startLive: string;
    stopLive: string;
    send: string;
    reset: string;
    approveOrder: string;
    readAloud: string;
    detectedLanguage: string;
    nodeTrace: string;
    orderSummary: string;
    demoScenarios: string;
  };
  statuses: Record<OrderStatus, string>;
}

const EN_STRINGS: UiStrings = {
  appName: 'AutoKirshak-AI',
  appSubtitle: 'Operations Control Tower',
  syntheticNotice: 'SYNTHETIC DEMO DATA — Operational records & prices are demo fixtures; crop profiles cite MoAFW/NHB/ICAR.',
  loginTitle: 'AutoKirshak-AI Enterprise Sign In',
  loginSubtitle: 'Multilingual Agentic Agricultural Input Distribution Control Tower',
  signIn: 'Sign In',
  logout: 'Sign Out',
  languageLabel: 'Language',
  stateLabel: 'State',
  dateLabel: 'Business Date',
  searchPlaceholder: 'Search orders, SKUs, dealers...',
  applyFilters: 'Apply',
  resetFilters: 'Reset',
  noData: 'No matching records found for the selected filters.',
  loading: 'Loading operational data...',
  unauthorized: 'Your role does not have permission to access this operational action.',
  groups: {
    overview: 'OVERVIEW',
    operations: 'OPERATIONS',
    intelligence: 'INTELLIGENCE',
    aiPlatform: 'AI PLATFORM',
    governance: 'GOVERNANCE',
    system: 'SYSTEM',
  },
  nav: {
    'command-centre': 'Command Centre',
    'business-overview': 'Business Overview',
    orders: 'Orders',
    voice: 'Voice Order Workspace',
    inventory: 'Inventory',
    catalogue: 'Products & Catalogue',
    'pricing-credit': 'Pricing & Credit',
    fulfilment: 'Fulfilment',
    dealers: 'Retailers & Dealers',
    analytics: 'Analytics',
    'regional-insights': 'Regional Insights',
    'agent-control': 'Agent Control Centre',
    'agent-traces': 'Agent Execution Traces',
    'voice-analytics': 'Voice & Language Analytics',
    approvals: 'Approvals',
    audit: 'Audit Trail',
    'users-roles': 'User & Role Management',
    integrations: 'Integrations',
    'system-health': 'System Health',
    settings: 'Settings',
  },
  commandCentre: {
    title: 'Operations Command Centre',
    subtitle: 'Real-time visibility into distributor operations, orders, inventory, fulfilment and agent activity.',
    totalOrders: 'Total Orders',
    awaitingApproval: 'Awaiting Approval',
    confirmedOrders: 'Confirmed Orders',
    pendingFulfilment: 'Pending Fulfilment',
    inventoryAtRisk: 'Inventory at Risk',
    stockOutProducts: 'Stock-Out Products',
    activeRetailers: 'Active Retailers',
    orderValue: 'Authorized Order Value',
    orderTrend: 'Order Volume & Value Trend',
    statusDist: 'Order Status Distribution',
    regionalPerf: 'Regional Performance by State',
    inventoryRisk: 'Inventory Risk Matrix',
    cropDist: 'Crop-Wise Business Distribution',
    fulfilmentPerf: 'Fulfilment Performance',
    exceptionsTitle: 'Operational Exceptions Feed',
    recentOrdersTitle: 'Recent Activity Table',
  },
  voice: {
    title: 'Voice Order Workspace',
    subtitle: 'Multilingual voice/text capture → Gemini structured extraction → Deterministic validation → Human approval',
    startLive: 'Connect Gemini Live Audio',
    stopLive: 'Disconnect Live Audio',
    send: 'Process Request',
    reset: 'New Session',
    approveOrder: 'Approve & Commit Order',
    readAloud: 'Speak Read-Back',
    detectedLanguage: 'Detected Language',
    nodeTrace: 'Agent Workflow Trace',
    orderSummary: 'Validation & Transaction Summary',
    demoScenarios: 'End-to-End Verification Scenarios',
  },
  statuses: {
    DRAFT: 'Draft',
    NEEDS_CLARIFICATION: 'Needs Clarification',
    VALIDATING: 'Validating',
    PENDING_APPROVAL: 'Pending Approval',
    APPROVED: 'Approved',
    CONFIRMED: 'Confirmed',
    PARTIALLY_FULFILLED: 'Partially Fulfilled',
    FULFILLED: 'Fulfilled',
    CANCELLED: 'Cancelled',
    REJECTED: 'Rejected',
  },
};

export const TRANSLATIONS: Record<LanguageCode, UiStrings> = {
  'en-IN': EN_STRINGS,
  'hi-IN': {
    ...EN_STRINGS,
    appName: 'ऑटोकिर्शक-एआई',
    appSubtitle: 'संचालन नियंत्रण केंद्र',
    syntheticNotice: 'सिंथेटिक डेमो डेटा — सभी डीलर, मूल्य और स्टॉक प्रदर्शन हेतु हैं; फसल प्रोफ़ाइल MoAFW/NHB/ICAR पर आधारित हैं।',
    loginTitle: 'ऑटोकिर्शक-एआई एंटरप्राइज़ लॉगिन',
    loginSubtitle: 'बहुभाषी कृषि इनपुट वितरण संचालन नियंत्रण केंद्र',
    signIn: 'लॉगिन करें',
    logout: 'लॉगआउट',
    languageLabel: 'भाषा',
    stateLabel: 'राज्य',
    dateLabel: 'कार्य तिथि',
    searchPlaceholder: 'ऑर्डर, SKU, डीलर खोजें...',
    applyFilters: 'लागू करें',
    resetFilters: 'रीसेट',
    noData: 'चयनित फ़िल्टर के लिए कोई रिकॉर्ड नहीं मिला।',
    loading: 'डेटा लोड हो रहा है...',
    groups: {
      overview: 'अवलोकन',
      operations: 'संचालन',
      intelligence: 'विश्लेषण',
      aiPlatform: 'एआई प्लेटफ़ॉर्म',
      governance: 'शासन',
      system: 'सिस्टम',
    },
    nav: {
      'command-centre': 'कमांड सेंटर',
      'business-overview': 'व्यापार अवलोकन',
      orders: 'ऑर्डर प्रबंधन',
      voice: 'वॉइस ऑर्डर कार्यक्षेत्र',
      inventory: 'इन्वेंटरी और स्टॉक',
      catalogue: 'उत्पाद सूची',
      'pricing-credit': 'मूल्य और क्रेडिट',
      fulfilment: 'पूर्ति और प्रेषण',
      dealers: 'डीलर और खुदरा विक्रेता',
      analytics: 'एनालिटिक्स',
      'regional-insights': 'क्षेत्रीय अंतर्दृष्टि',
      'agent-control': 'एजेंट नियंत्रण केंद्र',
      'agent-traces': 'एजेंट निष्पादन ट्रेस',
      'voice-analytics': 'वॉइस और भाषा विश्लेषण',
      approvals: 'स्वीकृति कतार',
      audit: 'ऑडिट ट्रेल',
      'users-roles': 'उपयोगकर्ता और भूमिकाएं',
      integrations: 'एकीकरण',
      'system-health': 'सिस्टम स्वास्थ्य',
      settings: 'सेटिंग्स',
    },
    commandCentre: {
      ...EN_STRINGS.commandCentre,
      title: 'संचालन कमांड सेंटर',
      subtitle: 'वितरक संचालन, ऑर्डर, इन्वेंटरी, पूर्ति और एजेंट गतिविधि की रीयल-टाइम निगरानी।',
      totalOrders: 'कुल ऑर्डर',
      awaitingApproval: 'स्वीकृति लंबित',
      confirmedOrders: 'पुष्ट ऑर्डर',
      pendingFulfilment: 'लंबित पूर्ति',
      inventoryAtRisk: 'जोखिम वाला स्टॉक',
      stockOutProducts: 'स्टॉक-आउट उत्पाद',
      activeRetailers: 'सक्रिय विक्रेता',
      orderValue: 'अधिकृत ऑर्डर मूल्य',
    },
    voice: {
      ...EN_STRINGS.voice,
      title: 'वॉइस ऑर्डर कार्यक्षेत्र',
      startLive: 'जेमिनी लाइव ऑडियो जोड़ें',
      stopLive: 'लाइव ऑडियो बंद करें',
      send: 'अनुरोध भेजें',
      reset: 'नया सत्र',
      approveOrder: 'ऑर्डर स्वीकृत और कन्फर्म करें',
      readAloud: 'ऑर्डर पढ़कर सुनाएं',
      detectedLanguage: 'पहचानी गई भाषा',
      nodeTrace: 'एजेंट वर्कफ़्लो ट्रेस',
      orderSummary: 'सत्यापन और लेनदेन सारांश',
    },
    statuses: {
      DRAFT: 'ड्राफ्ट',
      NEEDS_CLARIFICATION: 'स्पष्टीकरण आवश्यक',
      VALIDATING: 'सत्यापन जारी',
      PENDING_APPROVAL: 'स्वीकृति लंबित',
      APPROVED: 'स्वीकृत',
      CONFIRMED: 'कन्फर्म',
      PARTIALLY_FULFILLED: 'आंशिक पूर्ति',
      FULFILLED: 'पूर्ण',
      CANCELLED: 'रद्द',
      REJECTED: 'अस्वीकृत',
    },
  },
  'te-IN': {
    ...EN_STRINGS,
    appName: 'ఆటోకిర్షక్-AI',
    appSubtitle: 'ఆపరేషన్స్ కంట్రోల్ టవర్',
    syntheticNotice: 'సింథటిక్ డెమో డేటా — డీలర్లు, ధరలు మరియు స్టాక్ ప్రదర్శన కొరకు మాత్రమే.',
    loginTitle: 'ఆటోకిర్షక్-AI ఎంటర్‌ప్రైజ్ లాగిన్',
    loginSubtitle: 'బహుభాషా వ్యవసాయ ఇన్‌పుట్ పంపిణీ కంట్రోల్ టవర్',
    signIn: 'లాగిన్',
    logout: 'లాగ్‌అవుట్',
    languageLabel: 'భాష',
    stateLabel: 'రాష్ట్రం',
    dateLabel: 'తేదీ',
    searchPlaceholder: 'ఆర్డర్లు, SKU, డీలర్లను వెతకండి...',
    applyFilters: 'వర్తించు',
    resetFilters: 'రీసెట్',
    noData: 'ఎంచుకున్న ఫిల్టర్‌లకు డేటా లేదు.',
    loading: 'డేటా లోడ్ అవుతోంది...',
    groups: {
      overview: 'అవలోకనం',
      operations: 'కార్యకలాపాలు',
      intelligence: 'విశ్లేషణ',
      aiPlatform: 'AI ప్లాట్‌ఫారమ్',
      governance: 'పాలన',
      system: 'సిస్టమ్',
    },
    nav: {
      'command-centre': 'కమాండ్ సెంటర్',
      'business-overview': 'బిజినెస్ అవలోకనం',
      orders: 'ఆర్డర్లు',
      voice: 'వాయిస్ ఆర్డర్ వర్క్‌స్పేస్',
      inventory: 'ఇన్వెంటరీ & స్టాక్',
      catalogue: 'ఉత్పత్తి జాబితా',
      'pricing-credit': 'ధర & క్రెడిట్',
      fulfilment: 'సరఫరా & డిస్పాచ్',
      dealers: 'డీలర్లు & రిటైలర్లు',
      analytics: 'అనలిటిక్స్',
      'regional-insights': 'ప్రాంతీయ గణాంకాలు',
      'agent-control': 'ఏజెంట్ కంట్రోల్ సెంటర్',
      'agent-traces': 'ఏజెంట్ ట్రేసులు',
      'voice-analytics': 'వాయిస్ & భాషా విశ్లేషణ',
      approvals: 'ఆమోదాలు',
      audit: 'ఆడిట్ ట్రైల్',
      'users-roles': 'వినియోగదారులు & పాత్రలు',
      integrations: 'ఇంటిగ్రేషన్లు',
      'system-health': 'సిస్టమ్ హెల్త్',
      settings: 'సెట్టింగ్స్',
    },
    commandCentre: {
      ...EN_STRINGS.commandCentre,
      title: 'ఆపరేషన్స్ కమాండ్ సెంటర్',
      totalOrders: 'మొత్తం ఆర్డర్లు',
      awaitingApproval: 'ఆమోదం పెండింగ్',
      confirmedOrders: 'నిర్ధారించిన ఆర్డర్లు',
      pendingFulfilment: 'సరఫరా పెండింగ్',
      inventoryAtRisk: 'స్టాక్ ప్రమాదం',
      stockOutProducts: 'స్టాక్ లేనివి',
      activeRetailers: 'క్రియాశీల డీలర్లు',
      orderValue: 'మొత్తం ఆర్డర్ విలువ',
    },
    voice: {
      ...EN_STRINGS.voice,
      title: 'వాయిస్ ఆర్డర్ వర్క్‌స్పేస్',
      startLive: 'జెమిని లైవ్ ఆడియో కనెక్ట్',
      stopLive: 'ఆడియో ఆపండి',
      send: 'పంపండి',
      reset: 'కొత్త సెషన్',
      approveOrder: 'ఆర్డర్ ఆమోదించి నిర్ధారించండి',
      readAloud: 'వాయిస్ రీడ్-బ్యాక్',
      detectedLanguage: 'గుర్తించిన భాష',
      nodeTrace: 'ఏజెంట్ దశలు',
      orderSummary: 'ఆర్డర్ & ధర సారాంశం',
    },
    statuses: {
      DRAFT: 'డ్రాఫ్ట్',
      NEEDS_CLARIFICATION: 'వివరణ అవసరం',
      VALIDATING: 'తనిఖీలో ఉంది',
      PENDING_APPROVAL: 'ఆమోదం పెండింగ్',
      APPROVED: 'ఆమోదించబడింది',
      CONFIRMED: 'నిర్ధారించబడింది',
      PARTIALLY_FULFILLED: 'పాక్షిక సరఫరా',
      FULFILLED: 'పూర్తయింది',
      CANCELLED: 'రద్దు చేయబడింది',
      REJECTED: 'తిరస్కరించబడింది',
    },
  },
  'ta-IN': {
    ...EN_STRINGS,
    appName: 'ஆட்டோகிர்ஷக்-AI',
    appSubtitle: 'செயல்பாட்டு கட்டுப்பாட்டு மையம்',
    syntheticNotice: 'மாதிரி தரவு — டீலர்கள், விலைகள் மற்றும் இருப்பு மதிப்புகள் டெமோ பயன்பாட்டிற்கானவை.',
    loginTitle: 'ஆட்டோகிர்ஷக்-AI உள்நுழைவு',
    loginSubtitle: 'பன்மொழி வேளாண் இடுபொருள் விநியோக கட்டுப்பாட்டு மையம்',
    signIn: 'உள்நுழைக',
    logout: 'வெளியேறு',
    languageLabel: 'மொழி',
    stateLabel: 'மாநிலம்',
    dateLabel: 'தேதி',
    searchPlaceholder: 'ஆர்டர், SKU, டீலர் தேடு...',
    applyFilters: 'பயன்படுத்து',
    resetFilters: 'மீட்டமை',
    noData: 'தேர்ந்தெடுத்த வடிகட்டிகளுக்கு தரவு இல்லை.',
    loading: 'தரவு ஏற்றப்படுகிறது...',
    groups: {
      overview: 'கண்ணோட்டம்',
      operations: 'செயல்பாடுகள்',
      intelligence: 'பகுப்பாய்வு',
      aiPlatform: 'AI தளம்',
      governance: 'ஆளுமை',
      system: 'அமைப்பு',
    },
    nav: {
      'command-centre': 'கட்டளை மையம்',
      'business-overview': 'வணிக கண்ணோட்டம்',
      orders: 'ஆர்டர்கள்',
      voice: 'குரல் ஆர்டர் பணியிடம்',
      inventory: 'சரக்கு இருப்பு',
      catalogue: 'தயாரிப்பு பட்டியல்',
      'pricing-credit': 'விலை & கடன்',
      fulfilment: 'விநியோகம்',
      dealers: 'டீலர்கள்',
      analytics: 'பகுப்பாய்வு',
      'regional-insights': 'பிராந்திய தகவல்',
      'agent-control': 'ஏஜென்ட் கட்டுப்பாட்டு மையம்',
      'agent-traces': 'செயல்பாட்டு தடங்கள்',
      'voice-analytics': 'குரல் & மொழி பகுப்பாய்வு',
      approvals: 'ஒப்புதல்கள்',
      audit: 'தணிக்கை பதிவு',
      'users-roles': 'பயனர் & பங்கு மேலாண்மை',
      integrations: 'ஒருங்கிணைப்புகள்',
      'system-health': 'அமைப்பு நிலை',
      settings: 'அமைப்புகள்',
    },
    commandCentre: {
      ...EN_STRINGS.commandCentre,
      title: 'செயல்பாட்டு கட்டளை மையம்',
      totalOrders: 'மொத்த ஆர்டர்கள்',
      awaitingApproval: 'ஒப்புதல் நிலுவை',
      confirmedOrders: 'உறுதி ஆர்டர்கள்',
      pendingFulfilment: 'விநியோக நிலுவை',
      inventoryAtRisk: 'குறைந்த இருப்பு',
      stockOutProducts: 'கையிருப்பு இல்லாதவை',
      activeRetailers: 'செயலில் உள்ள டீலர்கள்',
      orderValue: 'மொத்த ஆர்டர் மதிப்பு',
    },
    voice: {
      ...EN_STRINGS.voice,
      title: 'குரல் ஆர்டர் பணியிடம்',
      startLive: 'ஜெமினி லைவ் ஆடியோ இணைக்கவும்',
      stopLive: 'துண்டிக்கவும்',
      send: 'சமர்ப்பி',
      reset: 'புதிய அமர்வு',
      approveOrder: 'ஆர்டரை அங்கீகரித்து உறுதிசெய்',
      readAloud: 'மீண்டும் வாசிக்கவும்',
      detectedLanguage: 'கண்டறியப்பட்ட மொழி',
      nodeTrace: 'ஏஜென்ட் நிலைகள்',
      orderSummary: 'ஆர்டர் & விலை சுருக்கம்',
    },
    statuses: {
      DRAFT: 'வரைவு',
      NEEDS_CLARIFICATION: 'விளக்கம் தேவை',
      VALIDATING: 'சரிபார்க்கப்படுகிறது',
      PENDING_APPROVAL: 'ஒப்புதல் நிலுவையில்',
      APPROVED: 'ஒப்புதல் அளிக்கப்பட்டது',
      CONFIRMED: 'உறுதி செய்யப்பட்டது',
      PARTIALLY_FULFILLED: 'பகுதி விநியோகம்',
      FULFILLED: 'நிறைவடைந்தது',
      CANCELLED: 'ரத்து செய்யப்பட்டது',
      REJECTED: 'நிராகரிக்கப்பட்டது',
    },
  },
  'mr-IN': {
    ...EN_STRINGS,
    appName: 'ऑटोकिर्शक-AI',
    appSubtitle: 'संचालन नियंत्रण केंद्र',
    syntheticNotice: 'सिंथेटिक डेमो डेटा — सर्व डीलर्स, दर व साठा प्रात्यक्षिकासाठी आहेत; पीक संदर्भ MoAFW/NHB/ICAR वर आधारित.',
    loginTitle: 'ऑटोकिर्शक-AI एंटरप्राइझ लॉगिन',
    loginSubtitle: 'बहुभाषिक कृषी निविष्ठा वितरण नियंत्रण केंद्र',
    signIn: 'लॉगिन करा',
    logout: 'बाहेर पडा',
    languageLabel: 'भाषा',
    stateLabel: 'राज्य',
    dateLabel: 'कार्य दिनांक',
    searchPlaceholder: 'ऑर्डर, SKU, डीलर शोधा...',
    applyFilters: 'लागू करा',
    resetFilters: 'रीसेट',
    noData: 'निवडलेल्या फिल्टरसाठी नोंदी आढळल्या नाहीत.',
    loading: 'माहिती लोड होत आहे...',
    groups: {
      overview: 'आढावा',
      operations: 'संचालन',
      intelligence: 'विश्लेषण',
      aiPlatform: 'AI व्यासपीठ',
      governance: 'शासन',
      system: 'प्रणाली',
    },
    nav: {
      'command-centre': 'कमांड सेंटर',
      'business-overview': 'व्यवसाय आढावा',
      orders: 'ऑर्डर्स',
      voice: 'व्हॉइस ऑर्डर कार्यक्षेत्र',
      inventory: 'साठा व गोदाम',
      catalogue: 'उत्पादन सूची',
      'pricing-credit': 'दर व पत मर्यादा',
      fulfilment: 'पूर्तता व पाठवणी',
      dealers: 'डीलर्स व विक्रेते',
      analytics: 'विश्लेषण',
      'regional-insights': 'प्रादेशिक माहिती',
      'agent-control': 'एजंट नियंत्रण केंद्र',
      'agent-traces': 'एजंट कार्यान्वयन नोंदी',
      'voice-analytics': 'व्हॉइस व भाषा विश्लेषण',
      approvals: 'मंजुरी रांग',
      audit: 'ऑडिट नोंद',
      'users-roles': 'वापरकर्ते व भूमिका',
      integrations: 'एकीकरण',
      'system-health': 'प्रणाली आरोग्य',
      settings: 'सेटिंग्ज',
    },
    commandCentre: {
      ...EN_STRINGS.commandCentre,
      title: 'संचालन कमांड सेंटर',
      subtitle: 'वितरक संचालन, ऑर्डर्स, साठा, पूर्तता आणि एजंट कार्याचे थेट निरीक्षण.',
      totalOrders: 'एकूण ऑर्डर्स',
      awaitingApproval: 'मंजुरी प्रलंबित',
      confirmedOrders: 'निश्चित ऑर्डर्स',
      pendingFulfilment: 'पूर्तता प्रलंबित',
      inventoryAtRisk: 'धोकादायक साठा',
      stockOutProducts: 'साठा संपलेले',
      activeRetailers: 'सक्रिय विक्रेते',
      orderValue: 'अधिकृत ऑर्डर मूल्य',
    },
    voice: {
      ...EN_STRINGS.voice,
      title: 'व्हॉइस ऑर्डर कार्यक्षेत्र',
      startLive: 'जेमिनी लाईव्ह ऑडिओ जोडा',
      stopLive: 'लाईव्ह ऑडिओ बंद करा',
      send: 'पाठवा',
      reset: 'नवीन सत्र',
      approveOrder: 'ऑर्डर मंजूर व निश्चित करा',
      readAloud: 'ऑर्डर वाचून दाखवा',
      detectedLanguage: 'ओळखलेली भाषा',
      nodeTrace: 'एजंट प्रक्रिया टप्पे',
      orderSummary: 'पडताळणी व व्यवहार सारांश',
    },
    statuses: {
      DRAFT: 'मसुदा',
      NEEDS_CLARIFICATION: 'स्पष्टीकरण आवश्यक',
      VALIDATING: 'तपासणी सुरू',
      PENDING_APPROVAL: 'मंजुरी प्रलंबित',
      APPROVED: 'मंजूर',
      CONFIRMED: 'निश्चित',
      PARTIALLY_FULFILLED: 'अंशतः पूर्ण',
      FULFILLED: 'पूर्ण',
      CANCELLED: 'रद्द',
      REJECTED: 'नाकारले',
    },
  },
};

export function formatINR(value: number | string | null | undefined): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '₹0.00';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatIndianNumber(value: number): string {
  return new Intl.NumberFormat('en-IN').format(value);
}

export function formatLocaleDate(iso: string | null | undefined, lang: LanguageCode): string {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat(lang, {
    dateStyle: 'medium',
    timeStyle: iso.includes('T') ? 'short' : undefined,
  }).format(dt);
}
