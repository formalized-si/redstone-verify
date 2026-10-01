module add4(a0, a1, a2, a3, b0, b1, b2, b3, cin, s0, s1, s2, s3, cout);
  input a0, a1, a2, a3, b0, b1, b2, b3, cin;
  output s0, s1, s2, s3, cout;
  wire c1, c2, c3;
  assign s0 = a0 ^ b0 ^ cin;
  assign c1 = (a0 & b0) | (a0 & cin) | (b0 & cin);
  assign s1 = a1 ^ b1 ^ c1;
  assign c2 = (a1 & b1) | (a1 & c1) | (b1 & c1);
  assign s2 = a2 ^ b2 ^ c2;
  assign c3 = (a2 & b2) | (a2 & c2) | (b2 & c2);
  assign s3 = a3 ^ b3 ^ c3;
  assign cout = (a3 & b3) | (a3 & c3) | (b3 & c3);
endmodule
