from django.contrib.auth import authenticate, login, logout
from django.db import IntegrityError
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from .models import User, Listing, Category, Bid, Comment, Watchlist
from .forms import ListingForm, BidForm, CommentForm

def index(request):
    active_listings = Listing.objects.filter(is_active=True).order_by('-created_at')
    return render(request, "auctions/index.html", {
        "listings": active_listings
    })

def login_view(request):
    if request.method == "POST":
        username = request.POST["username"]
        password = request.POST["password"]
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return HttpResponseRedirect(reverse("index"))
        else:
            return render(request, "auctions/login.html", {
                "message": "Invalid username and/or password."
            })
    else:
        return render(request, "auctions/login.html")

def logout_view(request):
    logout(request)
    return HttpResponseRedirect(reverse("index"))

def register(request):
    if request.method == "POST":
        username = request.POST["username"]
        email = request.POST["email"]

        password = request.POST["password"]
        confirmation = request.POST["confirmation"]
        if password != confirmation:
            return render(request, "auctions/register.html", {
                "message": "Passwords must match."
            })

        try:
            user = User.objects.create_user(username, email, password)
            user.save()
        except IntegrityError:
            return render(request, "auctions/register.html", {
                "message": "Username already taken."
            })
        login(request, user)
        return HttpResponseRedirect(reverse("index"))
    else:
        return render(request, "auctions/register.html")

@login_required
def create_listing(request):
    if request.method == "POST":
        form = ListingForm(request.POST)
        if form.is_valid():
            listing = form.save(commit=False)
            listing.creator = request.user 
            listing.current_price = listing.starting_bid 
            listing.is_active = True 
            listing.save()
            
            messages.success(request, "Your listing has been created successfully!")
            return redirect('index') 
    else:
        form = ListingForm()
    
    return render(request, "auctions/create_listing.html", {
        "form": form
    })

def listing_detail(request, listing_id):
    listing = get_object_or_404(Listing, id=listing_id)
    is_on_watchlist = False
    is_creator = False
    has_won = False
    
    if request.user.is_authenticated:
        is_on_watchlist = Watchlist.objects.filter(user=request.user, listing=listing).exists()
        
        is_creator = (request.user == listing.creator)
        
        if not listing.is_active and listing.winner == request.user:
            has_won = True
    
    if request.method == "POST" and 'watchlist_action' in request.POST:
        if not request.user.is_authenticated:
            return redirect('login')
        
        action = request.POST['watchlist_action']
        if action == 'add':
            Watchlist.objects.create(user=request.user, listing=listing)
            messages.success(request, "Added to watchlist!")
        elif action == 'remove':
            Watchlist.objects.filter(user=request.user, listing=listing).delete()
            messages.success(request, "Removed from watchlist!")
        return redirect('listing_detail', listing_id=listing_id)
    
    bids = listing.bids.all().order_by('-amount')
    comments = listing.comments.all().order_by('-created_at')
    
    highest_bid = bids.first() if bids.exists() else None
    
    bid_form = BidForm()
    comment_form = CommentForm()
    
    return render(request, "auctions/listing_detail.html", {
        "listing": listing,
        "is_on_watchlist": is_on_watchlist,
        "is_creator": is_creator,
        "has_won": has_won,
        "bids": bids,
        "comments": comments,
        "bid_form": bid_form,
        "comment_form": comment_form,
        "highest_bid": highest_bid,
    })

@login_required
def place_bid(request, listing_id):
    listing = get_object_or_404(Listing, id=listing_id)
    
    if not listing.is_active:
        messages.error(request, "This auction has ended.")
        return redirect('listing_detail', listing_id=listing_id)
    
    if request.user == listing.creator:
        messages.error(request, "You cannot bid on your own listing.")
        return redirect('listing_detail', listing_id=listing_id)
    
    if request.method == "POST":
        form = BidForm(request.POST)
        if form.is_valid():
            bid = form.save(commit=False)
            bid.listing = listing
            bid.bidder = request.user
            
            highest_bid = listing.bids.order_by('-amount').first()

            if bid.amount < listing.starting_bid:
                messages.error(request, f"Bid must be at least ${listing.starting_bid} (starting bid)")
            elif highest_bid and bid.amount <= highest_bid.amount:
                messages.error(request, f"Bid must be greater than ${highest_bid.amount} (current highest bid)")
            elif bid.amount < listing.current_price:
                messages.error(request, f"Bid must be at least ${listing.current_price} (current price)")
            else:
                bid.save()
                listing.current_price = bid.amount
                listing.save()
                messages.success(request, "Your bid has been placed successfully!")
            
            return redirect('listing_detail', listing_id=listing_id)
    
    return redirect('listing_detail', listing_id=listing_id)

@login_required
def add_comment(request, listing_id):
    listing = get_object_or_404(Listing, id=listing_id)
    
    if request.method == "POST":
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.listing = listing
            comment.commenter = request.user
            comment.save()
            messages.success(request, "Comment added successfully!")
    
    return redirect('listing_detail', listing_id=listing_id)

@login_required
def close_auction(request, listing_id):
    listing = get_object_or_404(Listing, id=listing_id)
    
    if request.user != listing.creator:
        messages.error(request, "Only the listing creator can close the auction.")
        return redirect('listing_detail', listing_id=listing_id)
    
    if not listing.is_active:
        messages.error(request, "This auction is already closed.")
        return redirect('listing_detail', listing_id=listing_id)
    
    highest_bid = listing.bids.order_by('-amount').first()
    
    if highest_bid:
        listing.winner = highest_bid.bidder
        messages.success(request, f"Auction closed! Winner: {highest_bid.bidder.username}")
    else:
        messages.info(request, "Auction closed with no bids.")
    
    listing.is_active = False
    listing.save()
    
    return redirect('listing_detail', listing_id=listing_id)

@login_required
def watchlist(request):
    watchlist_items = Watchlist.objects.filter(user=request.user)
    watched_listings = [item.listing for item in watchlist_items]
    
    return render(request, "auctions/watchlist.html", {
        "listings": watched_listings
    })

def categories(request):
    all_categories = Category.objects.all().order_by('name')
    return render(request, "auctions/categories.html", {
        "categories": all_categories
    })

def category_listings(request, category_id):
    category = get_object_or_404(Category, id=category_id)
    active_listings = Listing.objects.filter(category=category, is_active=True).order_by('-created_at')
    
    return render(request, "auctions/category_listings.html", {
        "category": category,
        "listings": active_listings
    })