/* AuraGuard localization: English + Bangla for the core monitoring strings.
   The physical receiver alarms are language-independent; this covers the
   dashboard's safety-relevant text (hero state, navigation, key actions). */
'use strict';

const AG_I18N = {
  en: {
    nav: {home: 'Overview', telemetry: 'Live feed', history: 'History', settings: 'Settings', docs: 'Docs'},
    dash: 'Your Dashboard today',
    actions: {connect: 'Connect receiver', activity: 'View activity', lang: 'বাংলা'},
    hero: {
      waiting: ['Ready to connect', 'Waiting for receiver.', 'Connect the room receiver to begin monitoring.'],
      disconnected: ['Gateway disconnected', 'Connection interrupted.', 'Reconnecting to your local gateway.'],
      stale: ['Receiver unavailable', 'Waiting for an update.', 'Check the receiver’s USB connection.'],
      pairing: ['Receiver online', 'Waiting for baby unit.', 'The room receiver is ready for a Bluetooth connection.'],
      delayed: ['Signal delayed', 'Waiting for a signal.', 'The receiver is online. Baby-unit data is delayed.'],
      offline: ['Baby unit disconnected', 'Connection lost.', 'Check the baby unit and Bluetooth link.'],
      paused: ['Monitoring disarmed', 'Monitoring is paused.', 'Use ARM on the receiver to resume alarms.'],
      fall: ['Fall alert', 'Possible fall reported.', 'Check the baby unit. Use ACK on the receiver to clear the alert.'],
      cry: ['Sound alert', 'Sustained sound reported.', 'The receiver’s sound alert is active.'],
      muted: ['Receiver acknowledged', 'Alarm sound is muted.', 'The receiver’s temporary mute is active.'],
      normal: ['Monitoring active', 'Connected and monitoring.', 'No active alerts reported by the receiver.'],
      observing: ['Receiving live data', 'Receiver is online.', 'Waiting for the full receiver state.']
    }
  },
  bn: {
    nav: {home: 'সারসংক্ষেপ', telemetry: 'সরাসরি ফিড', history: 'ইতিহাস', settings: 'সেটিংস', docs: 'ডক'},
    dash: 'আজকের ড্যাশবোর্ড',
    actions: {connect: 'রিসিভার সংযুক্ত করুন', activity: 'কার্যকলাপ দেখুন', lang: 'English'},
    hero: {
      waiting: ['সংযোগের জন্য প্রস্তুত', 'রিসিভারের অপেক্ষায়।', 'মনিটরিং শুরু করতে রুম রিসিভার সংযুক্ত করুন।'],
      disconnected: ['গেটওয়ে সংযোগ বিচ্ছিন্ন', 'সংযোগ বিঘ্নিত হয়েছে।', 'লোকাল গেটওয়েতে পুনঃসংযোগ চলছে।'],
      stale: ['রিসিভার অনুপলব্ধ', 'আপডেটের অপেক্ষায়।', 'রিসিভারের USB সংযোগ পরীক্ষা করুন।'],
      pairing: ['রিসিভার অনলাইন', 'বেবি ইউনিটের অপেক্ষায়।', 'রুম রিসিভার ব্লুটুথ সংযোগের জন্য প্রস্তুত।'],
      delayed: ['সংকেত বিলম্বিত', 'সংকেতের অপেক্ষায়।', 'রিসিভার অনলাইন আছে। বেবি-ইউনিটের ডেটা দেরিতে আসছে।'],
      offline: ['বেবি ইউনিট সংযোগ বিচ্ছিন্ন', 'সংযোগ হারিয়েছে।', 'বেবি ইউনিট ও ব্লুটুথ লিংক পরীক্ষা করুন।'],
      paused: ['মনিটরিং বন্ধ', 'মনিটরিং বিরতিতে আছে।', 'অ্যালার্ম চালু করতে রিসিভারের ARM চাপুন।'],
      fall: ['পড়ে যাওয়ার সতর্কতা', 'সম্ভাব্য পতন রিপোর্ট হয়েছে।', 'বেবি ইউনিট দেখুন। সতর্কতা মুছতে রিসিভারের ACK চাপুন।'],
      cry: ['শব্দ সতর্কতা', 'ধারাবাহিক শব্দ রিপোর্ট হয়েছে।', 'রিসিভারের শব্দ সতর্কতা সক্রিয়।'],
      muted: ['রিসিভার স্বীকৃত', 'অ্যালার্ম শব্দ নীরব।', 'রিসিভারের সাময়িক নীরবতা সক্রিয়।'],
      normal: ['মনিটরিং সক্রিয়', 'সংযুক্ত ও মনিটরিং চলছে।', 'রিসিভার থেকে কোনো সক্রিয় সতর্কতা নেই।'],
      observing: ['সরাসরি ডেটা আসছে', 'রিসিভার অনলাইন।', 'সম্পূর্ণ রিসিভার অবস্থার অপেক্ষায়।']
    }
  }
};

if (typeof window !== 'undefined') window.AG_I18N = AG_I18N;
if (typeof module !== 'undefined') module.exports = AG_I18N;
