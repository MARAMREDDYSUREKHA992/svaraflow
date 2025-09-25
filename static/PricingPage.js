// PricingPage.js

import React from 'react';

const subscriptionPlans = [
  {
    name: 'Lite',
    price: '₹799',
    characterLimit: '50,000',
    link: 'https://rzp.io/rzp/8pO8eoT' // 👈 Add your Razorpay link here
  }
//   {
//     name: 'Basic',
//     price: '₹1,600',
//     characterLimit: '100,000',
//     link: 'YOUR_BASIC_SUBSCRIPTION_LINK' // 👈 Add your Razorpay link here
//   },
//   {
//     name: 'Pro',
//     price: '₹12,000',
//     characterLimit: '500,000',
//     link: 'YOUR_PRO_SUBSCRIPTION_LINK' // 👈 Add your Razorpay link here
//   },
//   {
//     name: 'Max',
//     price: '₹45,000',
//     characterLimit: 'Unlimited', // Assuming 'Max' has unlimited characters
//     link: 'YOUR_MAX_SUBSCRIPTION_LINK' // 👈 Add your Razorpay link here
//   }
];

const PricingPage = () => {
  const handleSubscribe = (url) => {
    if (url && !url.includes('YOUR_')) {
      window.open(url, '_blank');
    } else {
      console.error('Subscription link is not defined.');
      alert('Subscription for this plan is not yet available.');
    }
  };

  return (
    <div className="flex flex-wrap justify-center p-8 bg-gray-50">
      {/* Current Plan (Trial) */}
      <div className="w-full sm:w-1/2 md:w-1/4 p-4">
        <div className="border-2 border-purple-600 rounded-lg p-6 text-center bg-white h-full flex flex-col">
          <h3 className="text-lg font-semibold text-purple-600">Current Plan</h3>
          <p className="text-4xl font-bold my-4">Free</p>
          <ul className="text-left space-y-2 text-gray-600">
            <li>✔ 10,000 characters/month</li>
            <li>✔ Standard Voices</li>
            <li>✔ Community Support</li>
          </ul>
          <button className="mt-auto w-full bg-gray-600 text-white py-2 rounded-lg font-semibold cursor-default">
            This Is Your Plan
          </button>
        </div>
      </div>

      {/* Subscription Plans */}
      {subscriptionPlans.map((plan) => (
        <div key={plan.name} className="w-full sm:w-1/2 md:w-1/4 p-4">
          <div className="border rounded-lg p-6 text-center hover:shadow-lg transition-shadow duration-300 bg-white h-full flex flex-col">
            <h3 className="text-xl font-bold text-gray-800">{plan.name}</h3>
            <p className="text-3xl font-bold my-4">{plan.price}<span className="text-lg font-normal">/month</span></p>
            <ul className="text-left space-y-2 text-gray-600">
              <li>✔ {plan.characterLimit} characters/month</li>
              <li>✔ Standard Voices</li>
              <li>✔ Community Support</li>
            </ul>
            <button
              onClick={() => handleSubscribe(plan.link)}
              className="mt-auto w-full bg-purple-600 text-white py-2 rounded-lg font-semibold hover:bg-purple-700 transition-colors duration-300"
            >
              Subscribe Now
            </button>
          </div>
        </div>
      ))}
    </div>
  );
};

export default PricingPage;