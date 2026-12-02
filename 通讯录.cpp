#include<stdlib.h>
#include<string.h>
#include <stdio.h>
struct ContactTag
{
  int id;
  char use;
  char name[15];
  char phone[16];
  char email[32];
  int birth_date;
  char address[56];
};
typedef struct ContactTag Contact;
struct AddressBookTag
{
  int capacity;
  int size;
  Contact* contacts;
};
typedef struct AddressBookTag AddressBook;
int address_book_init(AddressBook* book, int n)
{
  book->capacity=0;
  book->size=0;
  book->contacts=NULL;
  if(n<0)
  {
    return -1;
  }
  Contact* arr=(Contact*)malloc(n*sizeof(Contact));
  if(arr==NULL)
  {
  	return -2;
  }
  book->capacity=n;
  book->contacts=arr;
  for(int i=0;i<n;i++)
  {
  	arr[i].use=0;
  	arr[i].id=i;
  }
  return 0;
}
void address_book_free(AddressBook* book)
{
	free(book->contacts);
	book->contacts=NULL;
	book->capacity=0;
	book->size=0;
}
void address_book_print(const AddressBook* book)
{
	printf("capacity=%d,size=%d\n",book->capacity,book->size);
	printf("id,use,name,phone,email,birth_date,address\n");
	for(int i=0;i<book->capacity;i++)
	{
		if(book->contacts[i].use==0)
		{
			printf("%d,0,,,,,\n",i);
		}
		else
		{
			printf("%d,1,%s,%s,%s,%d,%s\n",i,book->contacts[i].name,book->contacts[i].phone,book->contacts[i].email,book->contacts[i].birth_date,book->contacts[i].address);
		}
	}
}
int insert_contact(AddressBook* book, const char* name, const char* phone, const char* email, int birth_date, const char* address)
{
	if(book->capacity==0 || book->size==book->capacity)
	{
		return -1;
	}
	for(int i=0;i<book->capacity;i++)
	{
		if(book->contacts[i].use==0)
		{
			book->contacts[i].use=1;
			book->size++;
			if(address!=NULL)
			{
				strncpy(book->contacts[i].address,address,55);
				book->contacts[i].address[55]='\0';
			}
			if(name!=NULL)
			{
				strncpy(book->contacts[i].name,name,14);
				book->contacts[i].name[14]='\0';
			}
			if(phone!=NULL)
			{
				strncpy(book->contacts[i].phone,phone,15);
				book->contacts[i].phone[15]='\0';
			}
			if(email!=NULL)
			{
				strncpy(book->contacts[i].email,email,31);
				book->contacts[i].email[31]='\0';
			}
			if(birth_date)
				book->contacts[i].birth_date=birth_date;
			return i;
		}
	}
	return -1;
}
int delete_contact(AddressBook* book, int id)
{
	if(id<0 || id>=book->capacity || book->contacts[id].use==0)
	{
		return -1;
	}
	book->contacts[id].use=0;
	book->size--;
	return 0;
}
int update_contact(AddressBook* book, int id, const char* name, const char* phone, 
const char* email, int birth_date, const char* address)
{
	if(id<0 || id>=book->capacity || book->contacts[id].use==0)
	{
		return -1;
	}
	if(address!=NULL)
	{
		strncpy(book->contacts[id].address,address,55);
		book->contacts[id].address[55]='\0';
	}
	if(name!=NULL)
	{
		strncpy(book->contacts[id].name,name,14);
		book->contacts[id].name[14]='\0';
	}
	if(phone!=NULL)
	{
		strncpy(book->contacts[id].phone,phone,15);
		book->contacts[id].phone[15]='\0';
	}
	if(email!=NULL)
	{
		strncpy(book->contacts[id].email,email,31);
		book->contacts[id].email[31]='\0';
	}
	if(birth_date)
		book->contacts[id].birth_date=birth_date;
	return 0;
}
const Contact* select_contact(const AddressBook* book, const char* name, 
const char* phone, const char* email)
{
	if(book->capacity==0 || book->contacts == NULL)
	{
		return NULL;
	}
	for(int i=0;i<book->capacity;i++)
	{
		if(book->contacts[i].use==0)
		{
			continue;
		}
		if(name!=NULL)
		{
			if(strcmp(book->contacts[i].name,name)!=0)
			{
				continue;
			}
		}
		if(phone!=NULL)
		{
			if(strcmp(book->contacts[i].phone,phone)!=0)
			{
				continue;
			}
		}
		if(email!=NULL)
		{
			if(strcmp(book->contacts[i].email,email)!=0)
			{
				continue;
			}
		}
		return (const Contact*)&book->contacts[i];
	}
	return NULL;
}















